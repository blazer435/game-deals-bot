"""Работа с БД. Все обращения к SQLite идут через get_conn(), поэтому при росте проекта
замена на PostgreSQL сводится к переписыванию этого модуля и SQL-запросов."""
import glob
import os
import sqlite3
import time
from datetime import date, datetime

from config import DB_PATH, BACKUP_DIR, SALES


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db():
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


def max_slots(u) -> int:
    from config import FREE_SLOTS
    if get_tier(u) != "free":
        return 999
    return FREE_SLOTS + (u["bonus_slots"] or 0)


def fmt_date(ts: float) -> str:
    return time.strftime("%d.%m.%Y", time.localtime(ts))


def set_user_field(user_id: int, field: str, value):
    assert field in {"only_steam", "region", "notify_free", "notify_digest", "notify_sales", "lang", "steam_profile", "trial_used"}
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
    """Встроенный календарь + события, добавленные админом. -> [{'ru','en','start','end'}]"""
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
