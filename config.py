"""Настройки и константы бота. Всё, что можно менять без правки логики, лежит здесь."""
import json
import os
import re
from datetime import date
from urllib.parse import quote

# ----------------------------- окружение -----------------------------
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_PATH = os.environ.get("DB_PATH", "games.db")
BACKUP_DIR = os.environ.get("BACKUP_DIR", "backups")
ADMIN_IDS = {int(x) for x in re.findall(r"\d+", os.environ.get("ADMIN_IDS", ""))}
CHANNEL_ID = (os.environ.get("CHANNEL_ID") or "").strip() or None  # "@my_channel" или -100123...
CHANNEL_LANG = os.environ.get("CHANNEL_LANG", "ru")
SENTRY_DSN = os.environ.get("SENTRY_DSN")

# Партнёрские шаблоны: {"default": "https://net.example/go?url={url}", "fanatical": "...", "steam": "..."}
# Ключ — название магазина в нижнем регистре (как в STORES). Пусто = ссылки без обёртки.
try:
    AFFILIATES = {k.lower(): v for k, v in json.loads(os.environ.get("AFFILIATES", "{}")).items()}
except ValueError:
    AFFILIATES = {}
if os.environ.get("AFFILIATE_TEMPLATE") and "default" not in AFFILIATES:  # совместимость со старой версией
    AFFILIATES["default"] = os.environ["AFFILIATE_TEMPLATE"]

# ----------------------------- лимиты/интервалы -----------------------------
FREE_SLOTS = 3
FREE_CHECK_SECONDS = 7200
PRO_CHECK_SECONDS = 900
SMART_DROP = 0.25
WISHLIST_MAX_IMPORT = 60
SYNC_MAX_NEW_PER_RUN = 20
TRIAL_DAYS = 3
STEAM_BG_INTERVAL = float(os.environ.get("STEAM_BG_INTERVAL", "1.6"))  # пауза между фоновыми запросами к Steam

# ----------------------------- рефералка -----------------------------
REF_FRIENDS_FOR_PREMIUM = 5
REF_PREMIUM_DAYS = 30  # 0 = Premium навсегда

# ----------------------------- тарифы (Telegram Stars) -----------------------------
PLANS = {
    "premium": {"kind": "premium", "stars": 100,
                "title": "Premium навсегда", "desc": "Безлимит игр и полный импорт вишлиста Steam. Платёж разовый."},
    "pro_30": {"kind": "pro", "days": 30, "stars": 150,
               "title": "Pro на 30 дней", "desc": "Проверка цен каждые 15 минут, умные уведомления, автосинхронизация вишлиста, безлимит, без рекламы."},
    "pro_365": {"kind": "pro", "days": 365, "stars": 1200,
                "title": "Pro на 365 дней", "desc": "Pro на год со скидкой: быстрые проверки, умные уведомления, автосинхронизация, без рекламы."},
    "pro_30_ref": {"kind": "pro", "days": 30, "stars": 100, "ref_only": True,
                   "title": "Pro 30 дней (скидка)", "desc": "Pro на 30 дней по приглашённой цене."},
    "pro_sub": {"kind": "pro", "days": 30, "stars": 150, "subscription": True,
                "title": "Pro (подписка)", "desc": "Pro с автопродлением каждые 30 дней. Отмена в любой момент в настройках Stars."},
    "donate_50": {"kind": "donate", "stars": 50, "title": "Поддержать проект", "desc": "Спасибо за поддержку! ☕"},
    "donate_250": {"kind": "donate", "stars": 250, "title": "Поддержать проект ☕☕", "desc": "Огромное спасибо! ☕☕"},
}

REGIONS = {
    "by": {"name": "🇧🇾 СНГ ($)", "name_en": "🇧🇾 CIS ($)", "symbol": "$"},
    "ru": {"name": "🇷🇺 Россия (₽)", "name_en": "🇷🇺 Russia (₽)", "symbol": "₽"},
    "kz": {"name": "🇰🇿 Казахстан (₸)", "name_en": "🇰🇿 Kazakhstan (₸)", "symbol": "₸"},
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
    "киберпанк 2077": "Cyberpunk 2077", "сайберпанк": "Cyberpunk 2077",
    "рдр 2": "Red Dead Redemption 2", "рдр2": "Red Dead Redemption 2",
    "rdr 2": "Red Dead Redemption 2", "rdr2": "Red Dead Redemption 2",
    "элден ринг": "Elden Ring", "дарк соулс 3": "Dark Souls III",
    "скайрим": "The Elder Scrolls V: Skyrim", "фоллаут 4": "Fallout 4",
    "метро исход": "Metro Exodus", "сталкер": "S.T.A.L.K.E.R.: Shadow of Chernobyl",
    "дум": "DOOM", "дум этернал": "DOOM Eternal", "террария": "Terraria",
    "майнкрафт": "Minecraft", "дейз": "DayZ", "арк": "ARK: Survival Evolved",
    "пабг": "PUBG: BATTLEGROUNDS", "радуга": "Tom Clancy's Rainbow Six Siege",
    "фифа": "EA SPORTS FC", "хогвартс": "Hogwarts Legacy",
    "человек паук": "Marvel's Spider-Man Remastered", "год оф вар": "God of War",
    "ласт оф ас": "The Last of Us Part I", "балдурс гейт 3": "Baldur's Gate 3",
    "бг3": "Baldur's Gate 3", "bg3": "Baldur's Gate 3", "хэллдайверс 2": "HELLDIVERS 2",
    "палворлд": "Palworld", "фазмофобия": "Phasmophobia", "летал компани": "Lethal Company",
    "кс": "Counter-Strike 2", "кс 2": "Counter-Strike 2", "кс2": "Counter-Strike 2",
    "кс го": "Counter-Strike 2", "дота": "Dota 2", "дота 2": "Dota 2",
    "мафия": "Mafia: Definitive Edition", "хало": "Halo: The Master Chief Collection",
    "хитман": "HITMAN World of Assassination", "хадес": "Hades", "стардью вэлли": "Stardew Valley",
}

# Календарь распродаж Steam (источник: официальный график Valve, проверено на 30.11.2026).
# Новые даты можно добавлять командой админа /addsale без правки кода.
SALES = [
    {"ru": "Зимняя распродажа Steam", "en": "Steam Winter Sale", "start": date(2026, 12, 17), "end": date(2027, 1, 4)},
    {"ru": "Next Fest (февраль)", "en": "Steam Next Fest (February)", "start": date(2027, 2, 22), "end": date(2027, 3, 1)},
    {"ru": "Весенняя распродажа Steam", "en": "Steam Spring Sale", "start": date(2027, 3, 18), "end": date(2027, 3, 25)},
    {"ru": "Летняя распродажа Steam", "en": "Steam Summer Sale", "start": date(2027, 6, 24), "end": date(2027, 7, 8)},
]

# Приблизительные курсы на случай, если API курсов недоступен
FALLBACK_RATES = {"RUB": 90.0, "KZT": 520.0}


# ----------------------------- общие утилиты -----------------------------
def format_price(amount: float, region: str) -> str:
    symbol = REGIONS.get(region, REGIONS["by"])["symbol"]
    if region in ("ru", "kz"):
        val = int(round(amount)) if amount >= 10 else round(amount, 2)
        return f"{val} {symbol}"
    return f"{round(amount, 2)}$"


def steam_link(app_id) -> str:
    return f"https://store.steampowered.com/app/{app_id}/"


def steam_header_url(app_id) -> str:
    return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg" if app_id else ""


def affiliate_template(store: str):
    return AFFILIATES.get((store or "").lower()) or AFFILIATES.get("default")


def wrap_affiliate(url: str, store: str) -> str:
    tpl = affiliate_template(store)
    return tpl.replace("{url}", quote(url, safe="")) if tpl and url else url
