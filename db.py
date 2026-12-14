"""Работа с БД: PostgreSQL (если задан DATABASE_URL, например Neon) или локальный SQLite."""
import glob
import json
import os
import re
import sqlite3
import time
from datetime import datetime

from config import DB_PATH, BACKUP_DIR, SALES

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip() or None

if DATABASE_URL:
    import psycopg2
    import psycopg2.extras


def _pg_sql(sql: str) -> str:
    """Адаптирует SQLite-синтаксис запросов из бота под PostgreSQL."""
    s = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", sql, flags=re.I)
    if s != sql and "ON CONFLICT" not in s.upper():
        s = s.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    s = re.sub(r"\browid\b", "id", s)
    s = re.sub(r"\bMAX\s*\(\s*(COALESCE\([^)]+\))\s*,\s*\?\s*\)", r"GREATEST(\1, ?)", s, flags=re.I)
    s = re.sub(r'(?<!")\bend\b(?!")', '"end"', s)
    return s.replace("?", "%s")


class _PgCursorWrap:
    def __init__(self, cur):
        self._cur = cur

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self._cur)


class _PgConnWrap:
    """Обёртка над psycopg2 с интерфейсом, совместимым с sqlite3.Connection."""
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql: str, params=()):
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cur.execute(_pg_sql(sql), params)
        return _PgCursorWrap(cur)

    def executemany(self, sql: str, seq_of_params):
        if not seq_of_params:
            return
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cur.executemany(_pg_sql(sql), seq_of_params)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def get_conn():
    if DATABASE_URL:
        dsn = DATABASE_URL
        if "sslmode=" not in dsn:
            dsn += ("&" if "?" in dsn else "?") + "sslmode=require"
        return _PgConnWrap(psycopg2.connect(dsn, connect_timeout=30))
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db():
    if DATABASE_URL:
        conn = get_conn()
        for q in [
            '''CREATE TABLE IF NOT EXISTS tracked_games (
                id SERIAL PRIMARY KEY, user_id BIGINT, game_id TEXT, game_name TEXT,
                target_price DOUBLE PRECISION, current_price DOUBLE PRECISION,
                steam_app_id TEXT, buy_url TEXT, hist_low DOUBLE PRECISION,
                checks INTEGER DEFAULT 0, week_price DOUBLE PRECISION, added_ts DOUBLE PRECISION
            )''',
            '''CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0,
                only_steam INTEGER DEFAULT 0, bonus_slots INTEGER DEFAULT 0, referred_by BIGINT,
                region TEXT DEFAULT 'by', premium_until DOUBLE PRECISION DEFAULT 0,
                pro_until DOUBLE PRECISION DEFAULT 0, notify_free INTEGER DEFAULT 1,
                notify_digest INTEGER DEFAULT 1, notify_sales INTEGER DEFAULT 1,
                lang TEXT DEFAULT 'ru', trial_used INTEGER DEFAULT 0, steam_profile TEXT,
                quiz_xp INTEGER DEFAULT 0, quiz_streak INTEGER DEFAULT 0, quiz_best INTEGER DEFAULT 0,
                slot_cooldown_until DOUBLE PRECISION DEFAULT 0, quiz_day TEXT DEFAULT '', quiz_daily_used INTEGER DEFAULT 0
            )''',
            "CREATE TABLE IF NOT EXISTS sent_freebies (deal_id TEXT PRIMARY KEY)",
            '''CREATE TABLE IF NOT EXISTS referrals (
                referred_id BIGINT PRIMARY KEY, referrer_id BIGINT,
                rewarded INTEGER DEFAULT 0, created DOUBLE PRECISION
            )''',
            '''CREATE TABLE IF NOT EXISTS payments (
                id SERIAL PRIMARY KEY, user_id BIGINT, payload TEXT,
                stars INTEGER, charge_id TEXT, ts DOUBLE PRECISION
            )''',
            "CREATE TABLE IF NOT EXISTS chats (chat_id BIGINT PRIMARY KEY, title TEXT, lang TEXT DEFAULT 'ru', notify INTEGER DEFAULT 1)",
            "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)",
            'CREATE TABLE IF NOT EXISTS sales (id SERIAL PRIMARY KEY, name TEXT, start TEXT, "end" TEXT)',
            "CREATE TABLE IF NOT EXISTS sale_notified (key TEXT PRIMARY KEY)",
            "CREATE TABLE IF NOT EXISTS wishlist_ignored (user_id BIGINT, steam_app_id TEXT, PRIMARY KEY (user_id, steam_app_id))",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quiz_xp INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quiz_streak INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quiz_best INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS slot_cooldown_until DOUBLE PRECISION DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quiz_day TEXT DEFAULT ''",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quiz_daily_used INTEGER DEFAULT 0",
            "CREATE INDEX IF NOT EXISTS idx_tg_user ON tracked_games(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_tg_app ON tracked_games(steam_app_id)",
            "CREATE INDEX IF NOT EXISTS idx_ref_referrer ON referrals(referrer_id)",
        ]:
            conn.execute(q)
        conn.commit()
        conn.close()
        return

    conn = get_conn()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS tracked_games
                 (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL,
                  steam_app_id TEXT, buy_url TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0,
                  only_steam INTEGER DEFAULT 0, bonus_slots INTEGER DEFAULT 0, referred_by INTEGER,
                  region TEXT DEFAULT 'by')''')
    c.execute("CREATE TABLE IF NOT EXISTS sent_freebies (deal_id TEXT PRIMARY KEY)")
    c.execute('''CREATE TABLE IF NOT EXISTS referrals
                 (referred_id INTEGER PRIMARY KEY, referrer_id INTEGER, rewarded INTEGER DEFAULT 0, created REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS payments
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, payload TEXT, stars INTEGER,
                  charge_id TEXT, ts REAL)''')
    c.execute("CREATE TABLE IF NOT EXISTS chats (chat_id INTEGER PRIMARY KEY, title TEXT, lang TEXT DEFAULT 'ru', notify INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS sales (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, start TEXT, end TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS sale_notified (key TEXT PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS wishlist_ignored (user_id INTEGER, steam_app_id TEXT, PRIMARY KEY (user_id, steam_app_id))")

    for q in [
        "ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN bonus_slots INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referred_by INTEGER",
        "ALTER TABLE users ADD COLUMN region TEXT DEFAULT 'by'",
        "ALTER TABLE users ADD COLUMN premium_until REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN pro_until REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN notify_free INTEGER DEFAULT 1",
        "ALTER TABLE users ADD COLUMN notify_digest INTEGER DEFAULT 1",
        "ALTER TABLE users ADD COLUMN notify_sales INTEGER DEFAULT 1",
        "ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'ru'",
        "ALTER TABLE users ADD COLUMN trial_used INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN steam_profile TEXT",
        "ALTER TABLE users ADD COLUMN quiz_xp INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN quiz_streak INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN quiz_best INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN slot_cooldown_until REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN quiz_day TEXT DEFAULT ''",
        "ALTER TABLE users ADD COLUMN quiz_daily_used INTEGER DEFAULT 0",
        "ALTER TABLE tracked_games ADD COLUMN steam_app_id TEXT",
        "ALTER TABLE tracked_games ADD COLUMN buy_url TEXT",
        "ALTER TABLE tracked_games ADD COLUMN hist_low REAL",
        "ALTER TABLE tracked_games ADD COLUMN checks INTEGER DEFAULT 0",
        "ALTER TABLE tracked_games ADD COLUMN week_price REAL",
        "ALTER TABLE tracked_games ADD COLUMN added_ts REAL",
    ]:
        try:
            c.execute(q)
        except sqlite3.OperationalError:
            pass

    c.execute("CREATE INDEX IF NOT EXISTS idx_tg_user ON tracked_games(user_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tg_app ON tracked_games(steam_app_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_ref_referrer ON referrals(referrer_id)")
    conn.commit()
    conn.close()


# ----------------------------- пользователи/тарифы -----------------------------
def get_user(user_id: int, lang_hint: str = "ru"):
    conn = get_conn()
    conn.execute("INSERT OR IGNORE INTO users (user_id, lang) VALUES (?, ?)", (user_id, lang_hint))
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return row


def get_tier(u) -> str:
    now = time.time()
    if (u["pro_until"] or 0) > now:
        return "pro"
    if u["is_premium"] or (u["premium_until"] or 0) > now:
        return "premium"
    return "free"


def max_slots(u, is_sub: bool = False) -> int:
    from config import FREE_SLOTS, SUB_BONUS_SLOTS, PREMIUM_SLOTS
    tier = get_tier(u)
    if tier == "pro":
        return 999
    if tier == "premium":
        return PREMIUM_SLOTS + (u["bonus_slots"] or 0)
    base = FREE_SLOTS + (SUB_BONUS_SLOTS if is_sub else 0) + (u["bonus_slots"] or 0)
    if (u["slot_cooldown_until"] or 0) > time.time():
        return max(1, base - 1)
    return base


def fmt_date(ts: float) -> str:
    return time.strftime("%d.%m.%Y", time.localtime(ts))


def set_user_field(user_id: int, field: str, value):
    assert field in {
        "only_steam", "region", "notify_free", "notify_digest", "notify_sales",
        "lang", "steam_profile", "trial_used", "slot_cooldown_until", "quiz_day", "quiz_daily_used"
    }
    conn = get_conn()
    conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
    conn.commit()
    conn.close()


# ----------------------------- meta / распродажи -----------------------------
def meta_get(key: str, default=None):
    conn = get_conn()
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def meta_set(key: str, value):
    conn = get_conn()
    if value is None:
        conn.execute("DELETE FROM meta WHERE key = ?", (key,))
    else:
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    conn.commit()
    conn.close()


def list_sales():
    result = [dict(s) for s in SALES]
    conn = get_conn()
    for r in conn.execute("SELECT name, start, end FROM sales"):
        try:
            result.append({"ru": r["name"], "en": r["name"],
                           "start": datetime.strptime(r["start"], "%Y-%m-%d").date(),
                           "end": datetime.strptime(r["end"], "%Y-%m-%d").date()})
        except ValueError:
            continue
    conn.close()
    return result


# ----------------------------- бэкап -----------------------------
def backup_db(keep: int = 7) -> str:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    if DATABASE_URL:
        path = os.path.join(BACKUP_DIR, time.strftime("games-%Y%m%d-%H%M%S.json"))
        conn = get_conn()
        dump = {}
        for tbl in ("users", "tracked_games", "payments", "referrals", "chats", "meta", "sales", "sent_freebies", "sale_notified", "wishlist_ignored"):
            dump[tbl] = [{k: r[k] for k in r.keys()} for r in conn.execute(f"SELECT * FROM {tbl}")]
        conn.close()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dump, f, ensure_ascii=False, indent=2)
        files = sorted(glob.glob(os.path.join(BACKUP_DIR, "games-*.json")))
    else:
        path = os.path.join(BACKUP_DIR, time.strftime("games-%Y%m%d-%H%M%S.db"))
        src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(path)
        try:
            with dst:
                src.backup(dst)
        finally:
            src.close()
            dst.close()
        files = sorted(glob.glob(os.path.join(BACKUP_DIR, "games-*.db")))
        
    for old in files[:-keep]:
        try:
            os.remove(old)
        except OSError:
            pass
    return path
