import asyncio
import sqlite3
import os
import re
import time
import html
import difflib
import logging
from datetime import datetime, timezone
from urllib.parse import quote

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramBadRequest
from aiogram.types import (
    Message, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup,
    InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, CallbackQuery,
    BotCommand
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("gamebot")

# ======================================================================
#                              НАСТРОЙКИ
# ======================================================================
BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise SystemExit("Переменная окружения BOT_TOKEN не задана")

DB_PATH = os.environ.get("DB_PATH", "games.db")  # на Render/Railway укажи путь на постоянном диске
ADMIN_IDS = {int(x) for x in re.findall(r"\d+", os.environ.get("ADMIN_IDS", ""))}
# Партнёрская обёртка ссылок, например: "https://partner.example/go?url={url}". Пусто = без обёртки.
AFFILIATE_TEMPLATE = os.environ.get("AFFILIATE_TEMPLATE", "")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
}

CHEAPSHARK = "https://www.cheapshark.com/api/1.0"
CHEAPSHARK_REDIRECT = "https://www.cheapshark.com/redirect?dealID="
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch"
STEAM_APPDETAILS = "https://store.steampowered.com/api/appdetails"

# --- лимиты и тарифы ---
FREE_SLOTS = 3
FREE_CHECK_SECONDS = 7200      # Free: проверка цен раз в 2 часа
PRO_CHECK_SECONDS = 900        # Pro: каждые 15 минут
SMART_DROP = 0.25              # Pro: уведомлять о падении цены на 25%+ даже без достижения цели
WISHLIST_MAX_IMPORT = 60

# --- рефералка ---
REF_FRIENDS_FOR_PREMIUM = 5    # сколько АКТИВНЫХ друзей нужно для награды
REF_PREMIUM_DAYS = 30          # 0 = Premium навсегда, иначе на столько дней

PLANS = {
    "premium": {"kind": "premium", "title": "Premium навсегда", "stars": 100,
                "desc": "Безлимит игр и полный импорт вишлиста Steam. Платёж разовый."},
    "pro_30": {"kind": "pro", "days": 30, "title": "Pro на 30 дней", "stars": 150,
               "desc": "Всё из Premium + проверка цен каждые 15 минут, умные уведомления, приоритетная поддержка."},
    "pro_365": {"kind": "pro", "days": 365, "title": "Pro на 365 дней", "stars": 1200,
                "desc": "Pro на год со скидкой: проверка цен каждые 15 минут, умные уведомления, приоритет."},
    "donate_50": {"kind": "donate", "title": "Поддержать проект", "stars": 50,
                  "desc": "Спасибо, что помогаешь боту жить! ☕"},
    "donate_250": {"kind": "donate", "title": "Поддержать проект (большой кофе)", "stars": 250,
                   "desc": "Огромное спасибо за поддержку! ☕☕"},
}

REGIONS = {
    "by": {"name": "🇧🇾 СНГ ($)", "symbol": "$", "step": 1.0},
    "ru": {"name": "🇷🇺 Россия (₽)", "symbol": "₽", "step": 100.0},
    "kz": {"name": "🇰🇿 Казахстан (₸)", "symbol": "₸", "step": 500.0}
}

STORES = {
    "1": "Steam", "2": "GamersGate", "3": "GreenManGaming", "7": "GOG",
    "8": "Origin / EA App", "11": "Humble Store", "13": "Ubisoft Store",
    "15": "Fanatical", "21": "WinGameStore", "23": "GameBillet",
    "24": "Voidu", "25": "Epic Games Store", "27": "Gamesplanet",
    "28": "Gamesload", "29": "2Game", "30": "IndieGala",
    "31": "Blizzard Shop", "33": "DLGamer", "34": "Noctre", "35": "DreamGame"
}

ALIASES = {
    "раст": "Rust", "гта 5": "Grand Theft Auto V", "гта5": "Grand Theft Auto V",
    "gta 5": "Grand Theft Auto V", "gta5": "Grand Theft Auto V",
    "ведьмак 3": "The Witcher 3: Wild Hunt", "ведьмак": "The Witcher 3: Wild Hunt",
    "witcher 3": "The Witcher 3: Wild Hunt", "киберпанк": "Cyberpunk 2077",
    "киберпанк 2077": "Cyberpunk 2077", "рдр 2": "Red Dead Redemption 2",
    "рдр2": "Red Dead Redemption 2", "rdr 2": "Red Dead Redemption 2",
    "rdr2": "Red Dead Redemption 2", "элден ринг": "Elden Ring",
    "дарк соулс 3": "Dark Souls III", "скайрим": "The Elder Scrolls V: Skyrim",
    "фоллаут 4": "Fallout 4", "метро исход": "Metro Exodus",
    "сталкер": "S.T.A.L.K.E.R.: Shadow of Chernobyl", "дум": "DOOM",
    "дум этернал": "DOOM Eternal", "террария": "Terraria", "майнкрафт": "Minecraft",
    "дейз": "DayZ", "арк": "ARK: Survival Evolved", "пабг": "PUBG: BATTLEGROUNDS",
    "радуга": "Tom Clancy's Rainbow Six Siege", "фифа": "EA SPORTS FC",
    "хогвартс": "Hogwarts Legacy", "человек паук": "Marvel's Spider-Man Remastered",
    "год оф вар": "God of War", "ласт оф ас": "The Last of Us Part I",
    "балдурс гейт 3": "Baldur's Gate 3", "бг3": "Baldur's Gate 3",
    "bg3": "Baldur's Gate 3", "хэллдайверс 2": "HELLDIVERS 2",
    "палворлд": "Palworld", "фазмофобия": "Phasmophobia", "летал компани": "Lethal Company",
    "кс": "Counter-Strike 2", "кс 2": "Counter-Strike 2", "кс2": "Counter-Strike 2",
    "кс го": "Counter-Strike 2", "дота": "Dota 2", "дота 2": "Dota 2",
    "мафия": "Mafia: Definitive Edition", "хало": "Halo: The Master Chief Collection",
    "хитман": "HITMAN World of Assassination", "ведьмак 2": "The Witcher 2: Assassins of Kings Enhanced Edition",
    "сайберпанк": "Cyberpunk 2077", "хадес": "Hades", "стардью вэлли": "Stardew Valley",
}

MENU_BUTTONS = {
    "➕ Добавить игру", "📋 Мои игры", "🔥 Топ скидок", "🎁 Раздачи (0$)",
    "📥 Импорт Steam", "👥 Пригласить друга", "⚙️ Магазины", "👑 Премиум", "🆘 Поддержка"
}

LAST_MANUAL_REFRESH = {}
LAST_SUPPORT = {}
SUPPORT_MAP = {}  # (admin_chat_id, message_id) -> user_id
TOP_CACHE = {}    # region -> (ts, deals)
FREE_CACHE = {"ts": 0, "items": []}
PAGE_SIZE = 8

esc = html.escape


class AddGameStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_price = State()
    waiting_for_wishlist = State()


class SupportStates(StatesGroup):
    waiting_for_message = State()


# ======================================================================
#                              WEB / DB
# ======================================================================
async def handle(request):
    return web.Response(text="Bot is alive!")


async def start_web_server():
    app = web.Application()
    app.router.add_get('/', handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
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
    c.execute('''CREATE TABLE IF NOT EXISTS sent_freebies (deal_id TEXT PRIMARY KEY)''')
    c.execute('''CREATE TABLE IF NOT EXISTS referrals
                 (referred_id INTEGER PRIMARY KEY, referrer_id INTEGER, rewarded INTEGER DEFAULT 0, created REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS payments
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, payload TEXT, stars INTEGER,
                  charge_id TEXT, ts REAL)''')

    for q in [
        "ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN bonus_slots INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referred_by INTEGER",
        "ALTER TABLE users ADD COLUMN region TEXT DEFAULT 'by'",
        "ALTER TABLE users ADD COLUMN premium_until REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN pro_until REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN notify_free INTEGER DEFAULT 1",
        "ALTER TABLE tracked_games ADD COLUMN steam_app_id TEXT",
        "ALTER TABLE tracked_games ADD COLUMN buy_url TEXT",
    ]:
        try:
            c.execute(q)
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


def get_user(user_id: int):
    conn = get_conn()
    conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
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
    if get_tier(u) != "free":
        return 999
    return FREE_SLOTS + (u["bonus_slots"] or 0)


def tier_label(tier: str) -> str:
    return {"free": "Free", "premium": "👑 Premium", "pro": "🚀 Pro"}[tier]


def fmt_date(ts: float) -> str:
    return time.strftime("%d.%m.%Y", time.localtime(ts))


# ======================================================================
#                           УТИЛИТЫ ФОРМАТА
# ======================================================================
def format_price(amount: float, region: str) -> str:
    reg = REGIONS.get(region, REGIONS["by"])
    symbol = reg.get("symbol", "$")
    if region in ("ru", "kz"):
        val = int(round(amount)) if amount >= 10 else round(amount, 2)
        return f"{val} {symbol}"
    return f"{round(amount, 2)}$"


def get_steam_header_url(steam_app_id: str) -> str:
    if not steam_app_id:
        return ""
    return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{steam_app_id}/header.jpg"


def steam_link(app_id) -> str:
    return f"https://store.steampowered.com/app/{app_id}/"


def monetize_link(url: str) -> str:
    if url and AFFILIATE_TEMPLATE:
        return AFFILIATE_TEMPLATE.replace("{url}", quote(url, safe=""))
    return url


def a(url: str, text: str) -> str:
    return f'<a href="{esc(monetize_link(url), quote=True)}">{text}</a>'


def share_url(text: str, url: str) -> str:
    return f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(text)}"


# ======================================================================
#                              HTTP / STEAM
# ======================================================================
async def get_json(session: aiohttp.ClientSession, url: str, params=None, timeout: int = 10, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
                if resp.status in (429, 500, 502, 503, 504):
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                return None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            log.warning("HTTP error %s: %s", url, e)
            await asyncio.sleep(0.5 * (attempt + 1))
    return None


async def get_steam_details(session, app_id, region: str = "by"):
    """Возвращает dict(name, final, initial, discount) или None. final=None, если цены нет (не вышла/недоступна)."""
    if not app_id:
        return None
    data = await get_json(session, STEAM_APPDETAILS, {
        "appids": str(app_id), "cc": region, "l": "russian", "filters": "basic,price_overview"
    }, timeout=8)
    if not isinstance(data, dict):
        return None
    entry = data.get(str(app_id)) or {}
    if not entry.get("success"):
        return None
    info = entry.get("data") or {}
    po = info.get("price_overview")
    if po:
        return {
            "name": info.get("name"),
            "final": round(po.get("final", 0) / 100.0, 2),
            "initial": round(po.get("initial", 0) / 100.0, 2),
            "discount": int(po.get("discount_percent", 0)),
        }
    if info.get("is_free"):
        return {"name": info.get("name"), "final": 0.0, "initial": 0.0, "discount": 0}
    return {"name": info.get("name"), "final": None, "initial": None, "discount": 0}


async def get_steam_region_price(session, steam_app_id, region: str = "by"):
    d = await get_steam_details(session, steam_app_id, region)
    if d and d["final"] is not None:
        return d["final"], d["name"]
    return None, None


# ======================================================================
#                              ПОИСК ИГР
# ======================================================================
BAD_WORDS = ("soundtrack", "ost", "artbook", "art book", "dlc", "demo", "season pass",
             "upgrade", "wallpaper", "bonus content", "playtest", "dedicated server")


def norm_text(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())


def score_name(query: str, name: str) -> float:
    q, n = norm_text(query), norm_text(name)
    if not q or not n:
        return 0.0
    ratio = difflib.SequenceMatcher(None, q, n).ratio()
    if set(q.split()) <= set(n.split()):
        ratio += 0.25
    if n == q:
        ratio += 0.3
    elif n.startswith(q):
        ratio += 0.1
    return ratio


def is_junk(query: str, name: str) -> bool:
    nl, ql = name.lower(), query.lower()
    for w in BAD_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", nl) and not re.search(rf"\b{re.escape(w)}\b", ql):
            return True
    return False


def build_queries(raw: str):
    cleaned = raw.strip(' "\'«»“”').strip()
    key = re.sub(r"\s+", " ", cleaned.lower())
    queries = []
    if key in ALIASES:
        queries.append(ALIASES[key])
    else:
        close = difflib.get_close_matches(key, ALIASES.keys(), n=1, cutoff=0.86)
        if close:
            queries.append(ALIASES[close[0]])
    queries.append(cleaned)
    seen, result = set(), []
    for q in queries:
        if q and q.lower() not in seen:
            seen.add(q.lower())
            result.append(q)
    return result


async def steam_search_candidates(session, query: str, region: str):
    is_cyr = bool(re.search("[а-яА-ЯёЁ]", query))
    params = {"term": query, "l": "russian" if is_cyr else "english",
              "cc": region if region in ("ru", "kz") else "us"}
    data = await get_json(session, STEAM_SEARCH, params, timeout=8)
    items = data.get("items", []) if isinstance(data, dict) else []
    res = []
    for it in items:
        if it.get("type", "app") != "app":
            continue
        name = it.get("name", "")
        if not name or is_junk(query, name):
            continue
        res.append((score_name(query, name), str(it.get("id", "")), name))
    res.sort(key=lambda x: -x[0])
    return res


async def fetch_best_price(session, game_id, steam_app_id, region: str, only_steam: bool):
    """-> (price, store, link, steam_app_id, cheapest_ever) или None.
    Для RU/KZ учитывается только Steam (в этих регионах цена в местной валюте, CheapShark даёт $)."""
    game_id = str(game_id)
    sid = str(steam_app_id) if steam_app_id else ""
    deals, cheapest_ever, candidates = [], None, []

    if game_id.startswith("steam_"):
        sid = game_id[6:]
    else:
        data = await get_json(session, f"{CHEAPSHARK}/games", {"id": game_id})
        if isinstance(data, dict):
            deals = data.get("deals") or []
            if not sid:
                sid = str((data.get("info") or {}).get("steamAppID") or "")
            raw = (data.get("cheapestPriceEver") or {}).get("price")
            if raw and region == "by":
                try:
                    cheapest_ever = float(raw)
                except ValueError:
                    pass

    steam_price = None
    if sid:
        d = await get_steam_details(session, sid, region)
        if d and d["final"] is not None:
            steam_price = d["final"]
            candidates.append((steam_price, "Steam", steam_link(sid)))

    if region == "by":
        for d in deals:
            store_id = str(d.get("storeID", ""))
            if store_id == "1" and steam_price is not None:
                continue
            if only_steam and store_id != "1":
                continue
            try:
                price = float(d.get("price"))
            except (TypeError, ValueError):
                continue
            candidates.append((price, STORES.get(store_id, "Магазин"), f"{CHEAPSHARK_REDIRECT}{d.get('dealID')}"))

    if not candidates:
        return None
    price, store, link = min(candidates, key=lambda x: x[0])
    return price, store, link, sid, cheapest_ever


async def cheapshark_by_steam(session, app_id: str):
    data = await get_json(session, f"{CHEAPSHARK}/games", {"steamAppID": app_id})
    if isinstance(data, list) and data:
        return str(data[0].get("gameID"))
    return None


async def cheapshark_lookup(session, query: str, only_steam: bool, region: str):
    data = await get_json(session, f"{CHEAPSHARK}/games", {"title": query, "limit": 25, "exact": 0})
    if not isinstance(data, list) or not data:
        return None
    scored = []
    for g in data:
        name = g.get("external", "")
        if is_junk(query, name):
            continue
        s = score_name(query, name)
        if s >= 0.65:
            scored.append((s, -len(name), g))
    if not scored:
        return None
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    g = scored[0][2]
    gid = str(g.get("gameID"))
    res = await fetch_best_price(session, gid, g.get("steamAppID"), region, only_steam)
    if not res:
        return None
    price, store, link, sid, ce = res
    return gid, price, g.get("external", query), store, sid, ce, link


async def search_game(title: str, only_steam: bool = False, region: str = "by"):
    """-> (game_id, price, name, store, steam_app_id, cheapest_ever, buy_url) либо (None,)*7"""
    queries = build_queries(title)
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        tried = set()
        for q in queries:
            cands = await steam_search_candidates(session, q, region)
            for score, app_id, name in cands[:4]:
                if score < 0.45 or not app_id or app_id in tried:
                    continue
                tried.add(app_id)
                d = await get_steam_details(session, app_id, region)
                if not d or d["final"] is None:
                    continue
                clean = d["name"] or name
                # Если нужны все магазины — привязываем игру к CheapShark, чтобы сравнивать цены везде
                if not only_steam and region == "by":
                    cs_id = await cheapshark_by_steam(session, app_id)
                    if cs_id:
                        res = await fetch_best_price(session, cs_id, app_id, region, False)
                        if res:
                            price, store, link, sid, ce = res
                            return cs_id, price, clean, store, app_id, ce, link
                return f"steam_{app_id}", d["final"], clean, "Steam", app_id, None, steam_link(app_id)

        for q in queries:
            res = await cheapshark_lookup(session, q, only_steam, region)
            if res:
                return res
    return None, None, None, None, None, None, None


# ======================================================================
#                              ВИШЛИСТ STEAM
# ======================================================================
async def parse_steam_wishlist(profile_url: str, region: str, skip_ids: set, limit: int):
    """-> (games, error, total). games = [(priority, app_id, name, price)]"""
    cleaned = profile_url.strip().rstrip("/")
    steam_id64, vanity = None, None
    m_profile = re.search(r"steamcommunity\.com/profiles/(\d+)", cleaned)
    m_id = re.search(r"steamcommunity\.com/id/([^/?#]+)", cleaned)
    if m_profile:
        steam_id64 = m_profile.group(1)
    elif m_id:
        vanity = m_id.group(1)
    elif cleaned.isdigit() and len(cleaned) >= 15:
        steam_id64 = cleaned
    else:
        vanity = cleaned

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        if not steam_id64 and vanity:
            try:
                async with session.get(f"https://steamcommunity.com/id/{vanity}/?xml=1",
                                       timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    if resp.status == 200:
                        m = re.search(r"<steamID64>(\d+)</steamID64>", await resp.text())
                        if m:
                            steam_id64 = m.group(1)
            except Exception as e:
                log.warning("Ошибка резолва профиля Steam: %s", e)
        if not steam_id64:
            return None, "Не удалось определить профиль Steam. Проверь правильность ссылки.", 0

        data = await get_json(session, "https://api.steampowered.com/IWishlistService/GetWishlist/v1/",
                              {"steamid": steam_id64}, timeout=12)
        if not isinstance(data, dict):
            return None, "Не удалось получить список. Проверь, открыт ли профиль Steam (Приватность → Сведения об играх: Открыто).", 0
        items = (data.get("response") or {}).get("items") or []
        if not items:
            return None, "Список желаемого пуст или закрыт настройками приватности Steam.", 0

        prepared = []
        for idx, it in enumerate(items):
            pr = int(it.get("priority", 0) or 0)
            prepared.append((pr if pr > 0 else 10 ** 6 + idx, str(it.get("appid"))))
        prepared.sort(key=lambda x: x[0])
        total = len(prepared)
        todo = [(p, aid) for p, aid in prepared if aid not in skip_ids][:limit]

        sem = asyncio.Semaphore(5)

        async def one(pr, aid):
            async with sem:
                d = await get_steam_details(session, aid, region)
            if d:
                return pr, aid, d["name"] or f"App {aid}", d["final"]
            return pr, aid, f"App {aid}", None

        games = await asyncio.gather(*(one(p, aid) for p, aid in todo))
        games = sorted(games, key=lambda x: x[0])
        return games, None, total


# ======================================================================
#                         ТОП СКИДОК (Steam, по региону)
# ======================================================================
async def fetch_top_deals(region: str = "by"):
    cached = TOP_CACHE.get(region)
    if cached and time.time() - cached[0] < 1800:
        return cached[1]

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        data = await get_json(session, f"{CHEAPSHARK}/deals", {
            "storeID": "1", "onSale": 1, "sortBy": "Deal Rating", "steamRating": 80, "pageSize": 60
        })
        if not isinstance(data, list):
            return cached[1] if cached else []

        apps, seen = [], set()
        for d in data:
            aid = str(d.get("steamAppID") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            apps.append((aid, d))
            if len(apps) >= 20:
                break

        sem = asyncio.Semaphore(5)

        async def one(aid, d):
            async with sem:
                det = await get_steam_details(session, aid, region)
            if not det or det["final"] is None or det["discount"] < 30 or det["final"] <= 0:
                return None
            try:
                rating = int(d.get("steamRatingPercent") or 0)
            except ValueError:
                rating = 0
            return {"title": det["name"] or d.get("title", ""), "final": det["final"],
                    "initial": det["initial"], "discount": det["discount"],
                    "app_id": aid, "url": steam_link(aid), "rating": rating}

        results = [r for r in await asyncio.gather(*(one(aid, d) for aid, d in apps)) if r]
        strong = [r for r in results if r["discount"] >= 50]
        chosen = strong if len(strong) >= 4 else results
        chosen.sort(key=lambda x: (-x["discount"], -x["rating"]))
        chosen = chosen[:8]

    TOP_CACHE[region] = (time.time(), chosen)
    return chosen


# ======================================================================
#                              РАЗДАЧИ (0$)
# ======================================================================
def _parse_iso(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


async def fetch_epic_free(session):
    data = await get_json(session, "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions",
                          {"locale": "ru", "country": "RU", "allowCountries": "RU"})
    out = []
    try:
        elements = data["data"]["Catalog"]["searchStore"]["elements"]
    except (TypeError, KeyError):
        return out
    now = datetime.now(timezone.utc)
    for el in elements:
        try:
            for grp in (el.get("promotions") or {}).get("promotionalOffers") or []:
                for offer in grp.get("promotionalOffers") or []:
                    if (offer.get("discountSetting") or {}).get("discountPercentage") != 0:
                        continue
                    start, end = _parse_iso(offer.get("startDate")), _parse_iso(offer.get("endDate"))
                    if (start and start > now) or (end and end < now):
                        continue
                    slug = el.get("productSlug") or next(
                        (m.get("pageSlug") for m in (el.get("offerMappings") or []) if m.get("pageSlug")), None
                    ) or next(
                        (m.get("pageSlug") for m in ((el.get("catalogNs") or {}).get("mappings") or []) if m.get("pageSlug")), None
                    )
                    url = f"https://store.epicgames.com/ru/p/{slug}" if slug else "https://store.epicgames.com/ru/free-games"
                    image = next((i.get("url") for i in (el.get("keyImages") or [])
                                  if i.get("type") in ("OfferImageWide", "Thumbnail")), None)
                    worth = (((el.get("price") or {}).get("totalPrice") or {}).get("fmtPrice") or {}).get("originalPrice", "")
                    out.append({"title": el.get("title", ""), "worth": worth, "store": "Epic Games Store",
                                "url": url, "image": image,
                                "end": end.strftime("%d.%m %H:%M UTC") if end else ""})
        except Exception as e:
            log.warning("Epic parse error: %s", e)
    return out


async def fetch_gamerpower_free(session):
    data = await get_json(session, "https://www.gamerpower.com/api/giveaways",
                          {"platform": "pc", "type": "game", "sort-by": "date"})
    out = []
    if not isinstance(data, list):
        return out
    for g in data:
        if g.get("status") != "Active" or g.get("type") != "Game":
            continue
        title = re.sub(r"\s*\([^()]*\)\s*giveaway\s*$|\s*giveaway\s*$", "", g.get("title", ""), flags=re.I).strip()
        plats = [p.strip() for p in (g.get("platforms") or "").split(",") if p.strip() and p.strip().lower() != "pc"]
        worth = g.get("worth") or ""
        end = g.get("end_date") or ""
        out.append({"title": title, "worth": "" if worth == "N/A" else worth,
                    "store": ", ".join(plats) or "PC",
                    "url": g.get("open_giveaway_url") or g.get("gamerpower_url") or "",
                    "image": g.get("image") or g.get("thumbnail"),
                    "end": "" if end == "N/A" else end})
    return out


async def fetch_cheapshark_free(session):
    data = await get_json(session, f"{CHEAPSHARK}/deals", {"upperPrice": 0, "pageSize": 25})
    out = []
    if not isinstance(data, list):
        return out
    for d in data:
        try:
            if float(d.get("salePrice", 1)) != 0 or float(d.get("normalPrice", 0)) <= 0:
                continue
        except ValueError:
            continue
        out.append({"title": d.get("title", ""), "worth": f"{d.get('normalPrice')}$",
                    "store": STORES.get(str(d.get("storeID", "")), "Магазин"),
                    "url": f"{CHEAPSHARK_REDIRECT}{d.get('dealID')}", "image": d.get("thumb"), "end": ""})
    return out


async def fetch_free_games(force: bool = False):
    if not force and time.time() - FREE_CACHE["ts"] < 600 and FREE_CACHE["items"]:
        return FREE_CACHE["items"]
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        results = await asyncio.gather(
            fetch_epic_free(session), fetch_gamerpower_free(session), fetch_cheapshark_free(session),
            return_exceptions=True
        )
    merged, seen = [], set()
    for res in results:  # приоритет: Epic -> GamerPower -> CheapShark
        if isinstance(res, Exception):
            log.warning("Источник раздач упал: %s", res)
            continue
        for it in res:
            key = re.sub(r"[^a-z0-9а-я]", "", it["title"].lower())
            if not key or key in seen:
                continue
            seen.add(key)
            it["id"] = f"free:{key}"
            merged.append(it)
    FREE_CACHE["ts"] = time.time()
    FREE_CACHE["items"] = merged
    return merged


# ======================================================================
#                            ОТПРАВКА СООБЩЕНИЙ
# ======================================================================
async def safe_send(chat_id: int, text: str, photo: str = None, reply_markup=None) -> bool:
    for _ in range(2):
        try:
            if photo:
                try:
                    await bot.send_photo(chat_id, photo, caption=text, parse_mode="HTML", reply_markup=reply_markup)
                    return True
                except (TelegramRetryAfter, TelegramForbiddenError):
                    raise
                except TelegramBadRequest:
                    pass  # битая картинка/длинная подпись — шлём текстом
            await bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=reply_markup,
                                   disable_web_page_preview=True)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:
            return False
        except Exception as e:
            log.warning("send error to %s: %s", chat_id, e)
            return False
    return False


async def send_game_card(chat_id: int, steam_app_id: str, caption: str, reply_markup=None):
    await safe_send(chat_id, caption, get_steam_header_url(steam_app_id) or None, reply_markup)


async def broadcast(user_ids, text, photo=None):
    sent = 0
    for uid in user_ids:
        if await safe_send(uid, text, photo):
            sent += 1
        await asyncio.sleep(0.05)
    return sent


# ======================================================================
#                              КЛАВИАТУРЫ
# ======================================================================
def get_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить игру"), KeyboardButton(text="📋 Мои игры")],
            [KeyboardButton(text="🔥 Топ скидок"), KeyboardButton(text="🎁 Раздачи (0$)")],
            [KeyboardButton(text="📥 Импорт Steam"), KeyboardButton(text="👥 Пригласить друга")],
            [KeyboardButton(text="⚙️ Магазины"), KeyboardButton(text="👑 Премиум")],
            [KeyboardButton(text="🆘 Поддержка")],
        ], resize_keyboard=True
    )


def get_settings_keyboard(only_steam: int, region: str, notify_free: int = 1) -> InlineKeyboardMarkup:
    store_text = "🎮 Магазины: Только Steam" if only_steam else "🌐 Магазины: Все магазины"
    reg_text = f"🌍 Регион Steam: {REGIONS.get(region, REGIONS['by'])['name']}"
    free_text = "🎁 Уведомления о раздачах: ВКЛ" if notify_free else "🔕 Уведомления о раздачах: ВЫКЛ"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=store_text, callback_data="toggle_store")],
        [InlineKeyboardButton(text=reg_text, callback_data="cycle_region")],
        [InlineKeyboardButton(text=free_text, callback_data="toggle_free")],
    ])


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]])


def plans_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"👑 Premium навсегда — {PLANS['premium']['stars']} ⭐", callback_data="buy:premium")],
        [InlineKeyboardButton(text=f"🚀 Pro 30 дней — {PLANS['pro_30']['stars']} ⭐", callback_data="buy:pro_30")],
        [InlineKeyboardButton(text=f"🚀 Pro 365 дней — {PLANS['pro_365']['stars']} ⭐", callback_data="buy:pro_365")],
        [InlineKeyboardButton(text=f"☕ Поддержать {PLANS['donate_50']['stars']} ⭐", callback_data="buy:donate_50"),
         InlineKeyboardButton(text=f"☕☕ {PLANS['donate_250']['stars']} ⭐", callback_data="buy:donate_250")],
    ])


# ======================================================================
#                              РЕФЕРАЛКА
# ======================================================================
async def activate_referral(user_id: int):
    """Награда выдаётся, когда приглашённый реально начал пользоваться ботом (добавил игру)."""
    conn = get_conn()
    row = conn.execute("SELECT referrer_id FROM referrals WHERE referred_id = ? AND rewarded = 0", (user_id,)).fetchone()
    if not row:
        conn.close()
        return
    referrer_id = row["referrer_id"]
    conn.execute("UPDATE referrals SET rewarded = 1 WHERE referred_id = ?", (user_id,))
    conn.execute("UPDATE users SET bonus_slots = COALESCE(bonus_slots, 0) + 1 WHERE user_id IN (?, ?)", (referrer_id, user_id))
    active = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ? AND rewarded = 1", (referrer_id,)).fetchone()["c"]

    premium_text = ""
    if active == REF_FRIENDS_FOR_PREMIUM:
        if REF_PREMIUM_DAYS == 0:
            conn.execute("UPDATE users SET is_premium = 1 WHERE user_id = ?", (referrer_id,))
            premium_text = "\n\n🏆 <b>Бонус за 5 друзей: Premium НАВСЕГДА!</b>"
        else:
            conn.execute(
                "UPDATE users SET premium_until = MAX(COALESCE(premium_until, 0), ?) + ? WHERE user_id = ?",
                (time.time(), REF_PREMIUM_DAYS * 86400, referrer_id)
            )
            premium_text = f"\n\n🏆 <b>Бонус за {REF_FRIENDS_FOR_PREMIUM} друзей: Premium на {REF_PREMIUM_DAYS} дней!</b>"
    conn.commit()
    conn.close()

    left = max(0, REF_FRIENDS_FOR_PREMIUM - active)
    await safe_send(referrer_id,
                    f"🎉 <b>Твой друг начал пользоваться ботом!</b>\nТебе начислен <b>+1 слот</b>. "
                    f"Активных друзей: {active}/{REF_FRIENDS_FOR_PREMIUM}"
                    + (f" (до бонуса осталось: {left})" if left else "") + premium_text)
    await safe_send(user_id, "🎁 Ты пришёл по приглашению — тебе начислен <b>+1 бонусный слот</b>!")


# ======================================================================
#                            ДОБАВЛЕНИЕ ИГРЫ
# ======================================================================
async def process_add_game(message: Message, user_id: int, game_title: str, target_price: float, prefetched=None):
    u = get_user(user_id)
    tier = get_tier(u)
    only_steam = bool(u["only_steam"])
    region = u["region"] or "by"

    if prefetched is None:
        await message.answer(f"🔎 Ищу игру '<b>{esc(game_title)}</b>'...", parse_mode="HTML")
        res = await search_game(game_title, only_steam=only_steam, region=region)
    else:
        res = prefetched
    game_id, current_price, clean_title, store_name, steam_app_id, cheapest_ever, buy_url = res

    if not game_id or current_price is None:
        hint = " (включён фильтр <b>Только Steam</b> — попробуй переключить в ⚙️ Магазины)" if only_steam else ""
        reg_hint = "\nВ регионах РФ/КЗ ищутся только игры, доступные в Steam этого региона." if region in ("ru", "kz") else ""
        await message.answer(f"Игра не найдена или недоступна в твоём регионе{hint}.{reg_hint}\n"
                             "Попробуй написать название на английском.",
                             parse_mode="HTML", reply_markup=get_main_menu())
        return

    curr_fmt, targ_fmt = format_price(current_price, region), format_price(target_price, region)
    safe_title = esc(clean_title)
    sid = str(steam_app_id) if steam_app_id else ""

    conn = get_conn()
    existing = conn.execute(
        "SELECT rowid AS rid FROM tracked_games WHERE user_id = ? AND (game_id = ? OR (? != '' AND steam_app_id = ?))",
        (user_id, str(game_id), sid, sid)
    ).fetchone()

    if existing:
        conn.execute("UPDATE tracked_games SET target_price = ?, current_price = ?, steam_app_id = ?, buy_url = ? WHERE rowid = ?",
                     (target_price, current_price, sid, buy_url or "", existing["rid"]))
        conn.commit()
        conn.close()
        caption = (f"🔄 Игра <b>{safe_title}</b> уже была в твоём списке!\n"
                   f"Обновил целевую цену на <b>{targ_fmt}</b> (сейчас: <b>{curr_fmt}</b> в {esc(store_name)}).")
        await send_game_card(message.chat.id, sid, caption, reply_markup=get_main_menu())
        return

    count = conn.execute("SELECT COUNT(*) AS c FROM tracked_games WHERE user_id = ?", (user_id,)).fetchone()["c"]
    limit = max_slots(u)
    if count >= limit:
        conn.close()
        await message.answer(
            f"🚫 У тебя заняты все слоты ({count} из {limit}).\n\n"
            "Удали игру в 📋 Мои игры, пригласи друзей (+1 слот за каждого) "
            "или сними лимиты в разделе 👑 Премиум: /premium",
            parse_mode="HTML", reply_markup=get_main_menu())
        return

    history_note = ""
    if cheapest_ever is not None:
        history_note = f"\n📉 Исторический минимум: {format_price(cheapest_ever, region)}"
        if target_price < cheapest_ever:
            history_note += " (ниже твоей цели, придётся подождать)"

    conn.execute(
        "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, str(game_id), clean_title, target_price, current_price, sid, buy_url or ""))
    conn.execute("UPDATE users SET total_added = total_added + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

    if current_price <= target_price:
        caption = (f"🔥 Ого! {safe_title} уже стоит {curr_fmt} в {esc(store_name)} — дешевле твоей цели ({targ_fmt})!"
                   f"{history_note}\n👉 {a(buy_url, 'Открыть в магазине')}")
    else:
        caption = (f"✅ Добавлено в отслеживание!\nИгра: <b>{safe_title}</b>\n"
                   f"Цена сейчас: {curr_fmt} ({esc(store_name)})\nТвоя цель: {targ_fmt}{history_note}")
        if tier == "free":
            caption += "\n\n⚡ <i>Pro проверяет цены каждые 15 минут — /premium</i>"

    await send_game_card(message.chat.id, sid, caption, reply_markup=get_main_menu())
    await activate_referral(user_id)


# ======================================================================
#                                /START
# ======================================================================
@dp.message(CommandStart())
async def start_cmd(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    conn = get_conn()
    is_new = conn.execute("SELECT 1 FROM users WHERE user_id = ?", (uid,)).fetchone() is None

    referrer_id = None
    if is_new and command.args and command.args.startswith("ref_"):
        try:
            cand = int(command.args[4:])
        except ValueError:
            cand = None
        # реферер должен быть реальным пользователем бота, не самим собой
        if cand and cand != uid and conn.execute("SELECT 1 FROM users WHERE user_id = ?", (cand,)).fetchone():
            referrer_id = cand

    conn.execute("INSERT OR IGNORE INTO users (user_id, referred_by) VALUES (?, ?)", (uid, referrer_id))
    if referrer_id:
        conn.execute("INSERT OR IGNORE INTO referrals (referred_id, referrer_id, created) VALUES (?, ?, ?)",
                     (uid, referrer_id, time.time()))
    conn.commit()
    conn.close()

    if referrer_id:
        await safe_send(referrer_id, "👋 По твоей ссылке зашёл новый друг! Бонус придёт, как только он добавит первую игру.")

    u = get_user(uid)
    text = (
        "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
        "Слежу за ценами в <b>Steam (СНГ $, РФ ₽, Казахстан ₸)</b>, Epic, GOG и других магазинах, "
        "присылаю карточки игр со скидками и раздачи.\n\n"
        "👇 <b>Выбери действие в меню ниже</b> или отправь:\n<code>/add Ведьмак 3 10</code>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())
    await message.answer("Настройки магазинов и региона:",
                         reply_markup=get_settings_keyboard(u["only_steam"], u["region"] or "by", u["notify_free"] if u["notify_free"] is not None else 1))


# ======================================================================
#                           ПОДДЕРЖКА (в самом боте)
# ======================================================================
@dp.message(F.reply_to_message, F.from_user.id.in_(ADMIN_IDS))
async def admin_reply(message: Message):
    if message.text and message.text.startswith("/"):
        raise SkipHandler
    rep = message.reply_to_message
    uid = SUPPORT_MAP.get((message.chat.id, rep.message_id))
    if not uid:
        m = re.search(r"ID: (\d+)", rep.text or rep.caption or "")
        if m:
            uid = int(m.group(1))
    if not uid:
        raise SkipHandler
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✉️ Ответить", callback_data="support_start")]])
    try:
        await bot.send_message(uid, "💬 <b>Ответ поддержки:</b>", parse_mode="HTML")
        await message.copy_to(uid, reply_markup=kb)
        await message.reply("✅ Отправлено пользователю")
    except Exception as e:
        await message.reply(f"❌ Не удалось отправить: {e}")


async def _support_prompt(message: Message, state: FSMContext, extra: str = ""):
    if not ADMIN_IDS:
        await message.answer("Поддержка временно недоступна.")
        return
    await state.set_state(SupportStates.waiting_for_message)
    await message.answer(
        "🆘 <b>Поддержка</b>\n\nОпиши проблему или вопрос одним сообщением (можно приложить скриншот). "
        "Я передам обращение, ответ придёт сюда." + extra,
        parse_mode="HTML", reply_markup=cancel_kb())


@dp.message(Command("support"))
@dp.message(F.text == "🆘 Поддержка")
async def support_start(message: Message, state: FSMContext):
    await _support_prompt(message, state)


@dp.message(Command("paysupport"))
async def paysupport_cmd(message: Message, state: FSMContext):
    await _support_prompt(message, state, "\n\n💳 Если вопрос по оплате или возврату Stars — укажи, что именно куплено и когда.")


@dp.callback_query(F.data == "support_start")
async def support_start_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _support_prompt(callback.message, state)


@dp.message(SupportStates.waiting_for_message)
async def support_receive(message: Message, state: FSMContext):
    if message.text and (message.text.startswith("/") or message.text in MENU_BUTTONS):
        await state.clear()
        await message.answer("Обращение отменено.", reply_markup=get_main_menu())
        return
    uid = message.from_user.id
    now = time.time()
    if now - LAST_SUPPORT.get(uid, 0) < 30:
        await message.answer("⏳ Подожди немного перед следующим обращением.")
        return
    LAST_SUPPORT[uid] = now
    await state.clear()

    u = get_user(uid)
    tier = get_tier(u)
    badge = "🚀 PRO (приоритет)" if tier == "pro" else tier_label(tier)
    uname = f"@{message.from_user.username}" if message.from_user.username else "—"
    header = (f"🆘 <b>Обращение</b> · {badge}\nОт: {esc(message.from_user.full_name)} ({esc(uname)})\n"
              f"ID: <code>{uid}</code>\n\n<i>Ответь реплаем на это или следующее сообщение.</i>")
    delivered = 0
    for admin in ADMIN_IDS:
        try:
            h = await bot.send_message(admin, header, parse_mode="HTML")
            c = await message.copy_to(admin)
            SUPPORT_MAP[(admin, h.message_id)] = uid
            SUPPORT_MAP[(admin, c.message_id)] = uid
            delivered += 1
        except Exception as e:
            log.warning("support -> admin %s failed: %s", admin, e)
    if delivered:
        await message.answer("✅ Обращение отправлено. Ответим в этом чате.", reply_markup=get_main_menu())
    else:
        await message.answer("❌ Не удалось отправить обращение, попробуй позже.", reply_markup=get_main_menu())


# ======================================================================
#                           ДОБАВИТЬ ИГРУ (FSM)
# ======================================================================
@dp.message(F.text == "➕ Добавить игру")
async def btn_add_start(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_title)
    await message.answer("🎮 <b>Напиши название игры</b> (можно по-русски или сокращённо, например: "
                         "<i>Ведьмак 3</i>, <i>Раст</i>, <i>Cyberpunk 2077</i>):",
                         parse_mode="HTML", reply_markup=cancel_kb())


@dp.callback_query(F.data == "cancel_fsm")
async def cancel_fsm_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text("Действие отменено.")
    except TelegramBadRequest:
        pass
    await callback.answer()


@dp.message(AddGameStates.waiting_for_title)
async def fsm_receive_title(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Отправь название игры текстом.")
        return
    if message.text.startswith("/") or message.text in MENU_BUTTONS:
        await state.clear()
        await message.answer("Добавление прервано. Выбери нужное действие в меню.", reply_markup=get_main_menu())
        return

    region = get_user(message.from_user.id)["region"] or "by"
    symbol = REGIONS.get(region, REGIONS["by"])["symbol"]
    example_price = "500" if region == "ru" else ("3000" if region == "kz" else "10")
    await state.update_data(game_title=message.text.strip())
    await state.set_state(AddGameStates.waiting_for_price)
    await message.answer(f"💰 Отлично! Теперь введи <b>желаемую цену ({symbol})</b> для игры "
                         f"<b>{esc(message.text.strip())}</b> (например: <code>{example_price}</code>):",
                         parse_mode="HTML", reply_markup=cancel_kb())


@dp.message(AddGameStates.waiting_for_price)
async def fsm_receive_price(message: Message, state: FSMContext):
    try:
        target_price = float(re.sub(r'[^\d.,]', '', (message.text or "").strip()).replace(',', '.'))
        if target_price < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректное число, например: <code>10</code> или <code>500</code>", parse_mode="HTML")
        return
    data = await state.get_data()
    game_title = data.get("game_title")
    await state.clear()
    await process_add_game(message, message.from_user.id, game_title, target_price)


@dp.message(Command("add"))
async def add_game_cmd(message: Message, state: FSMContext):
    await state.clear()
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("Неверный формат. Пример: <code>/add Cyberpunk 2077 15</code>\n"
                             "Или нажми кнопку <b>➕ Добавить игру</b> в меню.", parse_mode="HTML")
        return
    try:
        target_price = float(re.sub(r'[^\d.,]', '', parts[-1]).replace(',', '.'))
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")
        return
    await process_add_game(message, message.from_user.id, " ".join(parts[1:-1]), target_price)


# ======================================================================
#                              ИМПОРТ ВИШЛИСТА
# ======================================================================
@dp.message(Command("wishlist"))
@dp.message(F.text == "📥 Импорт Steam")
async def wishlist_start(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_wishlist)
    await message.answer(
        "📥 <b>Импорт списка желаемого (Wishlist) из Steam</b>\n\n"
        "Отправь ссылку на свой профиль Steam (например: <code>https://steamcommunity.com/id/username</code> "
        "или <code>https://steamcommunity.com/profiles/76561198000000000</code>).\n\n"
        "<i>⚠️ В настройках приватности Steam доступ к «Игровой информации» должен быть открыт для всех.</i>",
        parse_mode="HTML", reply_markup=cancel_kb())


@dp.message(AddGameStates.waiting_for_wishlist)
async def wishlist_process(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Отправь ссылку на профиль текстом.")
        return
    if message.text.startswith("/") or message.text in MENU_BUTTONS:
        await state.clear()
        await message.answer("Импорт прерван. Выбери нужное действие в меню.", reply_markup=get_main_menu())
        return

    profile_input = message.text.strip()
    await state.clear()
    user_id = message.from_user.id
    u = get_user(user_id)
    tier = get_tier(u)
    region = u["region"] or "by"

    conn = get_conn()
    tracked = conn.execute("SELECT steam_app_id FROM tracked_games WHERE user_id = ?", (user_id,)).fetchall()
    conn.close()
    current_count = len(tracked)
    tracked_ids = {r["steam_app_id"] for r in tracked if r["steam_app_id"]}
    limit = max_slots(u)
    available = max(0, limit - current_count)

    if available == 0:
        await message.answer(f"🚫 Все слоты ({current_count}/{limit}) уже заняты!\n\nОсвободи место в <b>📋 Мои игры</b>, "
                             "пригласи друзей или сними лимиты: /premium", parse_mode="HTML", reply_markup=get_main_menu())
        return

    await message.answer("⏳ Загружаю твой список желаемого из Steam...")
    games, err, total = await parse_steam_wishlist(profile_input, region, tracked_ids,
                                                   limit=min(WISHLIST_MAX_IMPORT, available * 2 + 5))
    if err:
        await message.answer(f"❌ {esc(err)}", parse_mode="HTML", reply_markup=get_main_menu())
        return
    if not games:
        await message.answer("Все игры из вишлиста уже добавлены в твой список!", reply_markup=get_main_menu())
        return

    conn = get_conn()
    added, skipped = [], 0
    for _, app_id, name, price in games:
        if len(added) >= available:
            break
        if price is None or price <= 0:  # не вышла / недоступна в регионе / бесплатная
            skipped += 1
            continue
        target_p = round(price * 0.8, 2)
        conn.execute(
            "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, f"steam_{app_id}", name, target_p, price, app_id, steam_link(app_id)))
        added.append((name, price, target_p))
    if added:
        conn.execute("UPDATE users SET total_added = total_added + ? WHERE user_id = ?", (len(added), user_id))
    conn.commit()
    conn.close()

    if not added:
        await message.answer("Подходящих игр для отслеживания не нашлось (все бесплатные, не вышли или недоступны в регионе).",
                             reply_markup=get_main_menu())
        return

    text = f"✅ Импортировано игр из Steam: {len(added)} (цель = −20% от текущей цены):\n\n"
    for name, price, target_p in added[:25]:
        text += f"• {esc(name)} — сейчас {format_price(price, region)} → цель {format_price(target_p, region)}\n"
    if len(added) > 25:
        text += f"…и ещё {len(added) - 25}\n"
    if skipped:
        text += f"\nℹ️ Пропущено без цены/бесплатных: {skipped}"
    remaining = total - len(tracked_ids) - len(added) - skipped
    if tier == "free" and remaining > 0:
        text += f"\n\n🔒 В вишлисте осталось ещё ~{remaining} игр. Импорт без ограничений — /premium"
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())
    await activate_referral(user_id)


# ======================================================================
#                              СПИСОК ИГР
# ======================================================================
async def build_games_list_view(user_id: int, page: int = 0):
    u = get_user(user_id)
    region = u["region"] or "by"
    conn = get_conn()
    games = conn.execute("SELECT rowid AS rid, game_name, target_price, current_price, buy_url FROM tracked_games WHERE user_id = ? ORDER BY rowid",
                         (user_id,)).fetchall()
    conn.close()
    if not games:
        return None, None

    pages = (len(games) - 1) // PAGE_SIZE + 1
    page = max(0, min(page, pages - 1))
    chunk = games[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    text = f"📋 Твои отслеживаемые игры ({len(games)}) — стр. {page + 1}/{pages}:\n\n"
    buttons = [[InlineKeyboardButton(text="🔄 Проверить цены сейчас", callback_data="refresh_prices")]]
    for g in chunk:
        link_part = f" — {a(g['buy_url'], 'Магазин')}" if g["buy_url"] else ""
        text += (f"• {esc(g['game_name'])}{link_part}\n   Цель: {format_price(g['target_price'], region)} | "
                 f"Сейчас: {format_price(g['current_price'], region)}\n\n")
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {g['game_name'][:22]}", callback_data=f"del:{g['rid']}:{page}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"list:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"list:{page + 1}"))
    if nav:
        buttons.append(nav)
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.message(Command("list"))
@dp.message(F.text == "📋 Мои игры")
async def list_games(message: Message):
    text, kb = await build_games_list_view(message.from_user.id)
    if not text:
        await message.answer("У тебя пока нет отслеживаемых игр. Нажми ➕ Добавить игру или 📥 Импорт Steam!",
                             reply_markup=get_main_menu())
        return
    await message.answer(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("list:"))
async def list_page_callback(callback: CallbackQuery):
    page = int(callback.data.split(":")[1])
    text, kb = await build_games_list_view(callback.from_user.id, page)
    await callback.answer()
    if text:
        try:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
        except TelegramBadRequest:
            pass


@dp.callback_query(F.data.startswith("del:"))
async def delete_game_callback(callback: CallbackQuery):
    _, rowid_str, page_str = callback.data.split(":")
    user_id = callback.from_user.id
    conn = get_conn()
    conn.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (int(rowid_str), user_id))
    conn.commit()
    conn.close()
    await callback.answer("Игра удалена ✅")
    text, kb = await build_games_list_view(user_id, int(page_str))
    try:
        if not text:
            await callback.message.edit_text("Список отслеживаемых игр пуст.")
        else:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest:
        pass


@dp.message(Command("remove"))
async def remove_game(message: Message):
    try:
        _, raw_id = message.text.split(maxsplit=1)
        conn = get_conn()
        conn.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (int(raw_id), message.from_user.id))
        conn.commit()
        conn.close()
        await message.answer("Игра удалена из списка.")
    except ValueError:
        await message.answer("Используй кнопки в разделе 📋 Мои игры.")


# ======================================================================
#                         УВЕДОМЛЕНИЕ О СКИДКЕ / ОБНОВЛЕНИЕ
# ======================================================================
async def notify_drop(user_id, game_name, steam_app_id, new_price, last_price, target_price, store, link, region, tier):
    new_fmt, targ_fmt = format_price(new_price, region), format_price(target_price, region)
    if new_price <= target_price:
        reason = f"Цена упала до: {new_fmt} (твоя цель: {targ_fmt})"
    else:
        drop = round((1 - new_price / last_price) * 100) if last_price else 0
        reason = f"Цена упала на {drop}% — до {new_fmt}"
    caption = (f"🔥 СКИДКА!\nИгра: <b>{esc(game_name)}</b>\nМагазин: {esc(store)}\n{reason}\n"
               f"👉 {a(link, 'Забрать по скидке')}")
    if tier == "free":
        caption += "\n\n⚡ <i>Pro проверяет цены каждые 15 минут: /premium</i>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text="📢 Позвать друга в кооп",
        url=share_url(f"Смотри, на {game_name} сейчас скидка — всего {new_fmt} в {store}!", link or "https://t.me")
    )]])
    await send_game_card(user_id, steam_app_id, caption, reply_markup=kb)


@dp.callback_query(F.data == "refresh_prices")
async def refresh_prices_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    now = time.time()
    last_ts = LAST_MANUAL_REFRESH.get(user_id, 0)
    if now - last_ts < 60:
        await callback.answer(f"⏳ Подожди ещё {int(60 - (now - last_ts))} сек. перед следующим обновлением.", show_alert=True)
        return
    LAST_MANUAL_REFRESH[user_id] = now
    await callback.answer("🔄 Обновляю цены...")

    u = get_user(user_id)
    tier, region, only_steam = get_tier(u), u["region"] or "by", bool(u["only_steam"])
    conn = get_conn()
    games = conn.execute("SELECT rowid AS rid, game_id, game_name, target_price, current_price, steam_app_id FROM tracked_games WHERE user_id = ?",
                         (user_id,)).fetchall()
    updated, alerts = 0, []
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for g in games:
            try:
                res = await fetch_best_price(session, g["game_id"], g["steam_app_id"], region, only_steam)
                if not res:
                    continue
                new_price, store, link, sid, _ = res
                conn.execute("UPDATE tracked_games SET current_price = ?, buy_url = ? WHERE rowid = ?", (new_price, link, g["rid"]))
                updated += 1
                last = g["current_price"] or 0
                if new_price < last and new_price <= g["target_price"]:
                    alerts.append((g["game_name"], sid, new_price, last, g["target_price"], store, link))
            except Exception as e:
                log.warning("Ошибка ручного обновления %s: %s", g["game_name"], e)
    conn.commit()
    conn.close()

    for al in alerts:
        await notify_drop(user_id, al[0], al[1], al[2], al[3], al[4], al[5], al[6], region, tier)

    text, kb = await build_games_list_view(user_id)
    if text:
        try:
            await callback.message.edit_text(text + f"✅ Цены обновлены ({updated} игр)", parse_mode="HTML",
                                             reply_markup=kb, disable_web_page_preview=True)
        except TelegramBadRequest:
            pass


# ======================================================================
#                                ТОП СКИДОК
# ======================================================================
@dp.message(Command("top"))
@dp.message(F.text == "🔥 Топ скидок")
async def top_deals_cmd(message: Message):
    region = get_user(message.from_user.id)["region"] or "by"
    await message.answer("🔥 Собираю лучшие скидки на игры с высоким рейтингом...")
    deals = await fetch_top_deals(region)
    if not deals:
        await message.answer("Не удалось загрузить подборку. Попробуй через минуту.")
        return

    text = f"🔥 Топ скидок Steam — {REGIONS[region]['name']} (рейтинг 80%+):\n\n"
    buttons = []
    for d in deals:
        text += (f"🎮 <b>{esc(d['title'])}</b> (−{d['discount']}%)\n"
                 f"   {format_price(d['final'], region)} (было {format_price(d['initial'], region)}) — {a(d['url'], 'Открыть')}\n\n")
        buttons.append([InlineKeyboardButton(text=f"➕ Следить: {d['title'][:24]}", callback_data=f"qadd:{d['app_id']}")])
    text += "Нажми кнопку под списком, чтобы добавить игру в отслеживание (цель = −15% от текущей цены)."
    await message.answer(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
                         disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("qadd:"))
async def quick_add_from_top_callback(callback: CallbackQuery):
    app_id = callback.data.split(":", 1)[1]
    user_id = callback.from_user.id
    region = get_user(user_id)["region"] or "by"
    await callback.answer("Добавляю...")
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        d = await get_steam_details(session, app_id, region)
    if not d or d["final"] is None:
        await callback.message.answer("Не удалось быстро добавить игру. Попробуй через ➕ Добавить игру.")
        return
    target = round(d["final"] * 0.85, 2) if d["final"] > 0 else 0.0
    prefetched = (f"steam_{app_id}", d["final"], d["name"], "Steam", app_id, None, steam_link(app_id))
    await process_add_game(callback.message, user_id, d["name"], target, prefetched=prefetched)


# ======================================================================
#                                  РАЗДАЧИ
# ======================================================================
def freebie_text(item: dict, header: str = "") -> str:
    worth = f" (обычно {esc(item['worth'])})" if item.get("worth") else ""
    until = f"\n⏳ До: {esc(item['end'])}" if item.get("end") else ""
    return (f"{header}<b>{esc(item['title'])}</b>{worth}\nМагазин: {esc(item['store'])}{until}\n"
            f"👉 {a(item['url'], 'Забрать бесплатно')}")


@dp.message(Command("free"))
@dp.message(F.text == "🎁 Раздачи (0$)")
async def free_games_cmd(message: Message):
    await message.answer("🔎 Проверяю актуальные бесплатные раздачи...")
    freebies = await fetch_free_games()
    if not freebies:
        await message.answer("Сейчас нет активных раздач. Как только появится новая — я сразу пришлю уведомление!")
        return
    text = "🎁 Актуальные бесплатные раздачи:\n\n" + "\n\n".join(freebie_text(i, "• ") for i in freebies[:8])
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


async def check_freebies():
    try:
        freebies = await fetch_free_games(force=True)
        if not freebies:
            return
        conn = get_conn()
        already_seeded = conn.execute("SELECT COUNT(*) AS c FROM sent_freebies").fetchone()["c"] > 0
        new = []
        for it in freebies:
            if conn.execute("SELECT 1 FROM sent_freebies WHERE deal_id = ?", (it["id"],)).fetchone():
                continue
            conn.execute("INSERT INTO sent_freebies (deal_id) VALUES (?)", (it["id"],))
            new.append(it)
        conn.commit()
        users = [r["user_id"] for r in conn.execute("SELECT user_id FROM users WHERE COALESCE(notify_free, 1) = 1")]
        conn.close()
        # первый запуск (пустая таблица) — только запоминаем, чтобы не заспамить старыми раздачами
        if not already_seeded or not new:
            return
        for it in new:
            await broadcast(users, freebie_text(it, "🎁 <b>ХАЛЯВА!</b> Новая раздача!\n\n"), it.get("image"))
    except Exception as e:
        log.exception("check_freebies error: %s", e)


# ======================================================================
#                                РЕФЕРАЛКА (экран)
# ======================================================================
@dp.message(Command("ref"))
@dp.message(F.text == "👥 Пригласить друга")
async def referral_cmd(message: Message):
    user_id = message.from_user.id
    u = get_user(user_id)
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

    conn = get_conn()
    reg = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ?", (user_id,)).fetchone()["c"]
    active = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ? AND rewarded = 1", (user_id,)).fetchone()["c"]
    conn.close()

    share_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text="📤 Отправить ссылку другу",
        url=share_url("Лови крутого бота, который отслеживает скидки в Steam и раздачи в Epic Games! 👇", ref_link)
    )]])
    reward = "навсегда" if REF_PREMIUM_DAYS == 0 else f"на {REF_PREMIUM_DAYS} дней"
    tier = get_tier(u)
    status_line = (f"{tier_label(tier)} активен" if tier != "free"
                   else f"🎁 Бонусных слотов: +{u['bonus_slots'] or 0} (доступно: {max_slots(u)})")
    text = (
        "👥 <b>Приглашай друзей — получай слоты и Premium!</b>\n\n"
        "• Друг перешёл по ссылке и <b>добавил первую игру</b> → вам обоим +1 слот навсегда\n"
        f"• {REF_FRIENDS_FOR_PREMIUM} активных друзей → <b>Premium {reward}</b>\n\n"
        f"👤 Перешло по ссылке: {reg}\n✅ Активных: {active}/{REF_FRIENDS_FOR_PREMIUM}\n{status_line}\n\n"
        f"🔗 Твоя ссылка:\n{ref_link}"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=share_kb, disable_web_page_preview=True)


# ======================================================================
#                                НАСТРОЙКИ
# ======================================================================
def _settings_text(only_steam, region):
    mode_text = "только в Steam" if only_steam else "во всех магазинах (Steam, Epic, GOG и др.)"
    return (f"⚙️ Настройки поиска:\n• Источники: {mode_text}\n• Регион Steam: {REGIONS.get(region, REGIONS['by'])['name']}\n\n"
            "Нажми кнопки ниже, чтобы изменить параметры.\n"
            "<i>Для RU/KZ сравниваются только цены Steam в местной валюте.</i>")


@dp.message(Command("store"))
@dp.message(F.text == "⚙️ Магазины")
async def store_cmd(message: Message):
    u = get_user(message.from_user.id)
    region = u["region"] or "by"
    await message.answer(_settings_text(u["only_steam"], region), parse_mode="HTML",
                         reply_markup=get_settings_keyboard(u["only_steam"], region, u["notify_free"] if u["notify_free"] is not None else 1))


async def _update_user_field(callback: CallbackQuery, field: str, new_value):
    conn = get_conn()
    conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (new_value, callback.from_user.id))
    conn.commit()
    conn.close()
    u = get_user(callback.from_user.id)
    try:
        await callback.message.edit_reply_markup(
            reply_markup=get_settings_keyboard(u["only_steam"], u["region"] or "by", u["notify_free"] if u["notify_free"] is not None else 1))
    except TelegramBadRequest:
        pass


@dp.callback_query(F.data == "toggle_store")
async def toggle_store_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    new_mode = 0 if u["only_steam"] else 1
    await callback.answer("Теперь ищу ТОЛЬКО в Steam 🎮" if new_mode else "Теперь ищу ВО ВСЕХ магазинах 🌐")
    await _update_user_field(callback, "only_steam", new_mode)


@dp.callback_query(F.data == "cycle_region")
async def cycle_region_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    new_region = {"by": "ru", "ru": "kz", "kz": "by"}.get(u["region"] or "by", "by")
    await callback.answer(f"Выбран регион: {REGIONS[new_region]['name']}")
    await _update_user_field(callback, "region", new_region)


@dp.callback_query(F.data == "toggle_free")
async def toggle_free_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    cur = u["notify_free"] if u["notify_free"] is not None else 1
    new = 0 if cur else 1
    await callback.answer("Уведомления о раздачах включены 🎁" if new else "Уведомления о раздачах выключены 🔕")
    await _update_user_field(callback, "notify_free", new)


# ======================================================================
#                          ПРЕМИУМ / PRO / ОПЛАТА
# ======================================================================
@dp.message(Command("buy"))
@dp.message(Command("premium"))
@dp.message(F.text == "👑 Премиум")
async def premium_cmd(message: Message):
    u = get_user(message.from_user.id)
    tier = get_tier(u)
    conn = get_conn()
    used = conn.execute("SELECT COUNT(*) AS c FROM tracked_games WHERE user_id = ?", (message.from_user.id,)).fetchone()["c"]
    conn.close()

    if tier == "pro":
        status = f"🚀 Pro до {fmt_date(u['pro_until'])}"
    elif tier == "premium":
        status = "👑 Premium навсегда" if u["is_premium"] else f"👑 Premium до {fmt_date(u['premium_until'])}"
    else:
        status = "Free"
    slots = "∞" if tier != "free" else str(max_slots(u))

    text = (
        f"👑 <b>Тарифы</b>\nТвой статус: <b>{status}</b>\nСлоты: {used}/{slots}\n\n"
        f"<b>Free</b> — {FREE_SLOTS} слота (+1 за каждого друга), проверка цен раз в {FREE_CHECK_SECONDS // 3600} ч.\n\n"
        f"<b>👑 Premium</b> — {PLANS['premium']['stars']} ⭐ разово: безлимит игр, полный импорт вишлиста Steam.\n\n"
        f"<b>🚀 Pro</b> — от {PLANS['pro_30']['stars']} ⭐/мес: всё из Premium +\n"
        f"  • проверка цен каждые {PRO_CHECK_SECONDS // 60} минут (раньше всех поймаешь скидку)\n"
        f"  • умные уведомления: сообщу, если цена упала на {int(SMART_DROP * 100)}%+, даже когда цель ещё не достигнута\n"
        "  • приоритетная поддержка\n\n"
        "Оплата — Telegram Stars. Вопросы по оплате: /paysupport"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=plans_kb())


@dp.callback_query(F.data.startswith("buy:"))
async def buy_callback(callback: CallbackQuery):
    key = callback.data.split(":", 1)[1]
    plan = PLANS.get(key)
    if not plan:
        await callback.answer("Тариф не найден", show_alert=True)
        return
    await callback.answer()
    await bot.send_invoice(
        chat_id=callback.from_user.id, title=plan["title"], description=plan["desc"], payload=key,
        provider_token="", currency="XTR", prices=[LabeledPrice(label=plan["title"], amount=plan["stars"])])


@dp.pre_checkout_query()
async def process_pre_checkout_query(q: PreCheckoutQuery):
    if q.invoice_payload in PLANS:
        await bot.answer_pre_checkout_query(q.id, ok=True)
    else:
        await bot.answer_pre_checkout_query(q.id, ok=False, error_message="Неизвестный тариф, попробуй ещё раз.")


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    sp = message.successful_payment
    plan = PLANS.get(sp.invoice_payload)
    uid = message.from_user.id
    get_user(uid)
    conn = get_conn()
    conn.execute("INSERT INTO payments (user_id, payload, stars, charge_id, ts) VALUES (?, ?, ?, ?, ?)",
                 (uid, sp.invoice_payload, sp.total_amount, sp.telegram_payment_charge_id, time.time()))
    reply = "🎉 Оплата прошла успешно!"
    if plan and plan["kind"] == "premium":
        conn.execute("UPDATE users SET is_premium = 1 WHERE user_id = ?", (uid,))
        reply += "\n👑 Premium активирован навсегда. Все лимиты сняты!"
    elif plan and plan["kind"] == "pro":
        row = conn.execute("SELECT COALESCE(pro_until, 0) AS p FROM users WHERE user_id = ?", (uid,)).fetchone()
        new_until = max(time.time(), row["p"]) + plan["days"] * 86400
        conn.execute("UPDATE users SET pro_until = ? WHERE user_id = ?", (new_until, uid))
        reply += f"\n🚀 Pro активен до {fmt_date(new_until)}. Цены проверяю каждые {PRO_CHECK_SECONDS // 60} минут!"
    else:
        reply += "\n☕ Спасибо за поддержку проекта!"
    conn.commit()
    conn.close()
    await message.answer(reply, parse_mode="HTML", reply_markup=get_main_menu())
    for admin in ADMIN_IDS:
        await safe_send(admin, f"💰 Оплата: user <code>{uid}</code>, {sp.invoice_payload}, {sp.total_amount} ⭐\n"
                               f"charge: <code>{sp.telegram_payment_charge_id}</code>")


# ======================================================================
#                              АДМИН-КОМАНДЫ
# ======================================================================
@dp.message(Command("stats"), F.from_user.id.in_(ADMIN_IDS))
async def admin_stats(message: Message):
    conn = get_conn()
    now = time.time()
    q = lambda sql, *p: conn.execute(sql, p).fetchone()[0]
    text = (
        "📊 <b>Статистика</b>\n"
        f"Пользователей: {q('SELECT COUNT(*) FROM users')}\n"
        f"Premium: {q('SELECT COUNT(*) FROM users WHERE is_premium = 1 OR COALESCE(premium_until,0) > ?', now)}\n"
        f"Pro: {q('SELECT COUNT(*) FROM users WHERE COALESCE(pro_until,0) > ?', now)}\n"
        f"Отслеживаемых игр: {q('SELECT COUNT(*) FROM tracked_games')}\n"
        f"Платежей: {q('SELECT COUNT(*) FROM payments')} на {q('SELECT COALESCE(SUM(stars),0) FROM payments')} ⭐\n"
        f"Активных рефералов: {q('SELECT COUNT(*) FROM referrals WHERE rewarded = 1')}"
    )
    conn.close()
    await message.answer(text, parse_mode="HTML")


@dp.message(Command("broadcast"), F.from_user.id.in_(ADMIN_IDS))
async def admin_broadcast(message: Message, command: CommandObject):
    if not command.args:
        await message.answer("Использование: /broadcast текст (HTML разрешён). Подходит для новостей и рекламных постов.")
        return
    conn = get_conn()
    users = [r["user_id"] for r in conn.execute("SELECT user_id FROM users")]
    conn.close()
    await message.answer(f"Рассылаю {len(users)} пользователям...")
    sent = await broadcast(users, command.args)
    await message.answer(f"✅ Доставлено: {sent}/{len(users)}")


@dp.message(Command("grant"), F.from_user.id.in_(ADMIN_IDS))
async def admin_grant(message: Message, command: CommandObject):
    try:
        uid_s, days_s = (command.args or "").split()
        uid, days = int(uid_s), int(days_s)
    except ValueError:
        await message.answer("Использование: /grant user_id дни")
        return
    get_user(uid)
    conn = get_conn()
    row = conn.execute("SELECT COALESCE(pro_until, 0) AS p FROM users WHERE user_id = ?", (uid,)).fetchone()
    conn.execute("UPDATE users SET pro_until = ? WHERE user_id = ?", (max(time.time(), row["p"]) + days * 86400, uid))
    conn.commit()
    conn.close()
    await message.answer(f"✅ Pro выдан пользователю {uid} на {days} дн.")
    await safe_send(uid, f"🎁 Тебе выдан <b>Pro на {days} дней</b>!")


@dp.message(Command("refund"), F.from_user.id.in_(ADMIN_IDS))
async def admin_refund(message: Message, command: CommandObject):
    try:
        uid_s, charge_id = (command.args or "").split()
        await bot.refund_star_payment(user_id=int(uid_s), telegram_payment_charge_id=charge_id)
        await message.answer("✅ Возврат Stars выполнен. Не забудь при необходимости снять тариф (/grant не нужен — просто дождись окончания или обнули вручную).")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}\nИспользование: /refund user_id charge_id")


# ======================================================================
#                           ПРОВЕРКА ЦЕН (планировщик)
# ======================================================================
async def check_prices(mode: str = "regular"):
    """mode='pro' — каждые 15 мин для Pro; mode='regular' — раз в 2 часа для остальных."""
    try:
        log.info("Проверка цен (%s)...", mode)
        now = time.time()
        cond = "COALESCE(u.pro_until, 0) > ?" if mode == "pro" else "COALESCE(u.pro_until, 0) <= ?"
        conn = get_conn()
        rows = conn.execute(
            f'''SELECT t.rowid AS rid, t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, t.steam_app_id,
                       COALESCE(u.only_steam, 0) AS only_steam, COALESCE(u.region, 'by') AS region
                FROM tracked_games t LEFT JOIN users u ON t.user_id = u.user_id WHERE {cond}''', (now,)).fetchall()
        conn.close()

        cache, updates, alerts = {}, [], []
        async with aiohttp.ClientSession(headers=HEADERS) as session:
            for r in rows:
                try:
                    key = (str(r["game_id"]), r["steam_app_id"] or "", r["region"], bool(r["only_steam"]))
                    if key not in cache:
                        cache[key] = await fetch_best_price(session, key[0], key[1], key[2], key[3])
                        await asyncio.sleep(0.2)
                    res = cache[key]
                    if not res:
                        continue
                    new_price, store, link, sid, _ = res
                    updates.append((new_price, link, r["rid"]))
                    last = r["current_price"] or 0
                    hit_target = new_price <= r["target_price"]
                    smart = mode == "pro" and last > 0 and new_price <= last * (1 - SMART_DROP)
                    if new_price < last and (hit_target or smart):
                        alerts.append((r, new_price, last, store, link, sid))
                except Exception as e:
                    log.warning("Ошибка при проверке %s: %s", r["game_name"], e)

        conn = get_conn()
        conn.executemany("UPDATE tracked_games SET current_price = ?, buy_url = ? WHERE rowid = ?", updates)
        conn.commit()
        conn.close()

        tier = "pro" if mode == "pro" else "free"
        for r, new_price, last, store, link, sid in alerts:
            await notify_drop(r["user_id"], r["game_name"], sid or r["steam_app_id"], new_price, last,
                              r["target_price"], store, link, r["region"], tier)
            await asyncio.sleep(0.05)
    except Exception as e:
        log.exception("check_prices error: %s", e)


# ======================================================================
#                                  ЗАПУСК
# ======================================================================
async def main():
    init_db()
    await start_web_server()
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="add", description="Добавить игру: /add Название цена"),
        BotCommand(command="list", description="Мои игры"),
        BotCommand(command="top", description="Топ скидок"),
        BotCommand(command="free", description="Бесплатные раздачи"),
        BotCommand(command="premium", description="Premium / Pro"),
        BotCommand(command="ref", description="Пригласить друга"),
        BotCommand(command="support", description="Поддержка"),
    ])
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_prices, 'interval', seconds=FREE_CHECK_SECONDS, kwargs={"mode": "regular"},
                      max_instances=1, coalesce=True)
    scheduler.add_job(check_prices, 'interval', seconds=PRO_CHECK_SECONDS, kwargs={"mode": "pro"},
                      max_instances=1, coalesce=True)
    scheduler.add_job(check_freebies, 'interval', seconds=1800, max_instances=1, coalesce=True)
    scheduler.start()
    asyncio.create_task(check_freebies())  # первый запуск: запоминаем текущие раздачи без рассылки
    log.info("Бот запущен и работает!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
