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
CHANNEL_ID = (os.environ.get("CHANNEL_ID") or "").strip() or None
CHANNEL_LANG = os.environ.get("CHANNEL_LANG", "ru")
SENTRY_DSN = os.environ.get("SENTRY_DSN")

try:
    AFFILIATES = {k.lower(): v for k, v in json.loads(os.environ.get("AFFILIATES", "{}")).items()}
except ValueError:
    AFFILIATES = {}
if os.environ.get("AFFILIATE_TEMPLATE") and "default" not in AFFILIATES:
    AFFILIATES["default"] = os.environ["AFFILIATE_TEMPLATE"]

# ----------------------------- лимиты/интервалы -----------------------------
FREE_SLOTS = 3
SUB_BONUS_SLOTS = 2            # +2 слота за подписку на канал (итого 5 слотов)
PREMIUM_SLOTS = 20             # слотов на тарифе Premium
SLOT_COOLDOWN_FREE_H = 12      # остывание слота после удаления на Free (часов)
SLOT_COOLDOWN_SUB_H = 6        # остывание слота после удаления для подписчиков канала (часов)

TOP_FREE_LIMIT = 4             # сколько игр показывать в Топе скидок без подписки на канал
QUIZ_DAILY_FREE = 5            # попыток викторины в сутки без подписки
QUIZ_DAILY_SUB = 10            # попыток викторины в сутки с подпиской на канал

FREE_CHECK_SECONDS = 7200      # 2 часа для Free
PREMIUM_CHECK_SECONDS = 1800   # 30 минут для Premium
PRO_CHECK_SECONDS = 900        # 15 минут для Pro
SMART_DROP = 0.25
WISHLIST_MAX_IMPORT = 60
SYNC_MAX_NEW_PER_RUN = 20
TRIAL_DAYS = 3
STEAM_BG_INTERVAL = float(os.environ.get("STEAM_BG_INTERVAL", "1.6"))

# ----------------------------- рефералка и викторина -----------------------------
REF_FRIENDS_FOR_PREMIUM = 5
REF_PREMIUM_DAYS = 30
QUIZ_STREAK_FOR_PREMIUM = 10

# ----------------------------- тарифы (Telegram Stars) -----------------------------
PLANS = {
    "prem_30": {"kind": "premium", "days": 30, "stars": 50,
                "title": "Premium на 30 дней", "desc": "До 20 игр в слежении, проверка каждые 30 мин., полный импорт вишлиста, без кулдауна и рекламы."},
    "prem_90": {"kind": "premium", "days": 90, "stars": 120,
                "title": "Premium на 90 дней", "desc": "Premium на 3 месяца со скидкой 20%: до 20 игр, проверка каждые 30 мин., без рекламы."},
    "pro_30": {"kind": "pro", "days": 30, "stars": 150,
               "title": "Pro на 30 дней", "desc": "Безлимит игр, проверка каждые 15 мин., умные алерты об обвале цены 25%+, автосинк вишлиста."},
    "pro_365": {"kind": "pro", "days": 365, "stars": 750,
                "title": "Pro на 365 дней (VIP)", "desc": "Годовой абонемент Pro со скидкой ~60%: безлимит игр и проверка каждые 15 минут."},
    "pro_30_ref": {"kind": "pro", "days": 30, "stars": 100, "ref_only": True,
                   "title": "Pro 30 дней (скидка друга)", "desc": "Pro на 30 дней по специальной реферальной цене."},
    "pro_sub": {"kind": "pro", "days": 30, "stars": 150, "subscription": True,
                "title": "Pro (автопродление)", "desc": "Pro с автопродлением каждые 30 дней. Отмена в любой момент в настройках Stars."},
    "donate_15": {"kind": "donate", "stars": 15, "title": "На чай автору ☕", "desc": "Спасибо за поддержку развития бота!"},
    "donate_50": {"kind": "donate", "stars": 50, "title": "На оплату серверов 🚀", "desc": "Огромное спасибо за поддержку проекта!"},
}

REGIONS = {
    "by": {"name": "🏳️ СНГ ($)", "name_en": "🏳️ CIS ($)", "symbol": "$", "cc": "az", "code": "СНГ"},
    "ru": {"name": "🇷🇺 Россия (₽)", "name_en": "🇷🇺 Russia (₽)", "symbol": "₽", "cc": "ru", "code": "РФ"},
    "kz": {"name": "🇰🇿 Казахстан (₸)", "name_en": "🇰🇿 Kazakhstan (₸)", "symbol": "₸", "cc": "kz", "code": "КЗ"},
    "ua": {"name": "🇺🇦 Украина (₴)", "name_en": "🇺🇦 Ukraine (₴)", "symbol": "₴", "cc": "ua", "code": "УА"},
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

# База культовых игр на слабый ПК (проверенные хиты, которые идут даже на офисных ноутбуках)
LOW_SPEC_APPS = [
    ("105600", "Terraria"),
    ("413150", "Stardew Valley"),
    ("620", "Portal 2"),
    ("400", "Portal"),
    ("550", "Left 4 Dead 2"),
    ("322330", "Don't Starve Together"),
    ("367520", "Hollow Knight"),
    ("227300", "Euro Truck Simulator 2"),
    ("48700", "Mount & Blade: Warband"),
    ("250900", "The Binding of Isaac: Rebirth"),
    ("8930", "Sid Meier's Civilization V"),
    ("268500", "XCOM 2"),
    ("219740", "Don't Starve"),
    ("239030", "Papers, Please"),
    ("391540", "Undertale"),
    ("504230", "Celeste"),
    ("1145360", "Hades"),
    ("242760", "The Forest"),
    ("892970", "Valheim"),
    ("289070", "Sid Meier's Civilization VI"),
    ("220", "Half-Life 2"),
    ("211820", "Starbound"),
    ("294100", "RimWorld"),
    ("427520", "Factorio"),
    ("264710", "Subnautica"),
    ("72850", "The Elder Scrolls V: Skyrim"),
    ("22380", "Fallout: New Vegas"),
    ("17450", "Dragon Age: Origins"),
    ("20900", "The Witcher: Enhanced Edition"),
    ("20920", "The Witcher 2: Assassins of Kings"),
    ("286690", "Metro 2033 Redux"),
    ("287390", "Metro: Last Light Redux"),
    ("4500", "S.T.A.L.K.E.R.: Shadow of Chernobyl"),
    ("41700", "S.T.A.L.K.E.R.: Call of Pripyat"),
    ("12120", "Grand Theft Auto: San Andreas"),
    ("12210", "Grand Theft Auto IV"),
    ("200510", "XCOM: Enemy Unknown"),
    ("238460", "BattleBlock Theater"),
    ("204360", "Castle Crashers"),
    ("49520", "Borderlands 2"),
]

# База популярных кооперативных / сетевых игр «Поиграть с другом»
COOP_APPS = [
    ("1426210", "It Takes Two"),
    ("550", "Left 4 Dead 2"),
    ("322330", "Don't Starve Together"),
    ("739630", "Phasmophobia"),
    ("1966720", "Lethal Company"),
    ("553850", "HELLDIVERS 2"),
    ("1623730", "Palworld"),
    ("892970", "Valheim"),
    ("242760", "The Forest"),
    ("1326470", "Sons Of The Forest"),
    ("620", "Portal 2"),
    ("105600", "Terraria"),
    ("413150", "Stardew Valley"),
    ("252490", "Rust"),
    ("221100", "DayZ"),
    ("108600", "Project Zomboid"),
    ("346110", "ARK: Survival Evolved"),
    ("1172620", "Sea of Thieves"),
    ("548430", "Deep Rock Galactic"),
    ("1222700", "A Way Out"),
    ("1293830", "Forza Horizon 4"),
    ("1551360", "Forza Horizon 5"),
    ("49520", "Borderlands 2"),
    ("397540", "Borderlands 3"),
    ("230410", "Warframe"),
    ("1086940", "Baldur's Gate 3"),
    ("435150", "Divinity: Original Sin 2"),
    ("1245620", "ELDEN RING"),
    ("271590", "Grand Theft Auto V"),
    ("1174180", "Red Dead Redemption 2"),
    ("359550", "Tom Clancy's Rainbow Six Siege"),
    ("204360", "Castle Crashers"),
    ("238460", "BattleBlock Theater"),
    ("477160", "Human Fall Flat"),
    ("728880", "Overcooked! 2"),
    ("1517290", "Battlefield 2042"),
    ("1238840", "Battlefield 1"),
    ("582010", "Monster Hunter: World"),
    ("1446780", "Monster Hunter Rise"),
    ("289070", "Sid Meier's Civilization VI"),
]

# Пул игр для хардкорной викторины «Угадай игру по кадру» (группы похожих игр-ловушек)
QUIZ_GROUPS = [
    [("1245620", "ELDEN RING"), ("374320", "DARK SOULS III"), ("814380", "Sekiro: Shadows Die Twice"), ("1627720", "Lies of P"), ("1501750", "Lords of the Fallen")],
    [("1091500", "Cyberpunk 2077"), ("337000", "Deus Ex: Mankind Divided"), ("1139900", "Ghostrunner"), ("1332010", "Stray"), ("1222140", "Detroit: Become Human")],
    [("1174180", "Red Dead Redemption 2"), ("271590", "Grand Theft Auto V"), ("1547000", "Grand Theft Auto: San Andreas"), ("1030840", "Mafia: Definitive Edition"), ("1593500", "God of War")],
    [("292030", "The Witcher 3: Wild Hunt"), ("72850", "The Elder Scrolls V: Skyrim"), ("1086940", "Baldur's Gate 3"), ("990080", "Hogwarts Legacy"), ("379430", "Kingdom Come: Deliverance")],
    [("412020", "Metro Exodus"), ("286690", "Metro 2033 Redux"), ("4500", "S.T.A.L.K.E.R.: Shadow of Chernobyl"), ("377160", "Fallout 4"), ("264710", "Subnautica")],
    [("2050650", "Resident Evil 4"), ("1196590", "Resident Evil Village"), ("883710", "Resident Evil 2"), ("2124490", "SILENT HILL 2"), ("739630", "Phasmophobia")],
    [("1888930", "The Last of Us Part I"), ("2215430", "Ghost of Tsushima DIRECTOR'S CUT"), ("1659420", "UNCHARTED: Legacy of Thieves Collection"), ("1817070", "Marvel's Spider-Man Remastered"), ("2420110", "Horizon Forbidden West")],
    [("105600", "Terraria"), ("413150", "Stardew Valley"), ("367520", "Hollow Knight"), ("1145360", "Hades"), ("504230", "Celeste")],
    [("252490", "Rust"), ("221100", "DayZ"), ("108600", "Project Zomboid"), ("242760", "The Forest"), ("892970", "Valheim")],
    [("553850", "HELLDIVERS 2"), ("548430", "Deep Rock Galactic"), ("2183900", "Warhammer 40,000: Space Marine 2"), ("782330", "DOOM Eternal"), ("1238840", "Battlefield 1")],
]

SALES = [
    {"ru": "Зимняя распродажа Steam", "en": "Steam Winter Sale", "start": date(2026, 12, 17), "end": date(2027, 1, 4)},
    {"ru": "Next Fest (февраль)", "en": "Steam Next Fest (February)", "start": date(2027, 2, 22), "end": date(2027, 3, 1)},
    {"ru": "Весенняя распродажа Steam", "en": "Steam Spring Sale", "start": date(2027, 3, 18), "end": date(2027, 3, 25)},
    {"ru": "Летняя распродажа Steam", "en": "Steam Summer Sale", "start": date(2027, 6, 24), "end": date(2027, 7, 8)},
]

FALLBACK_RATES = {"RUB": 90.0, "KZT": 520.0, "UAH": 41.5}

# ----------------------------- общие утилиты -----------------------------

def format_price(amount: float, region: str) -> str:
    symbol = REGIONS.get(region, REGIONS["by"])["symbol"]
    if region in ("ru", "kz", "ua"):
        val = int(round(amount)) if amount >= 10 else round(amount, 2)
        return f"{val:,} {symbol}".replace(",", " ")
    return f"${round(amount, 2):.2f}"

def steam_link(app_id) -> str:
    return f"https://store.steampowered.com/app/{app_id}/"

def steam_header_url(app_id) -> str:
    return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg" if app_id else ""

def affiliate_template(store: str):
    return AFFILIATES.get((store or "").lower()) or AFFILIATES.get("default")

def wrap_affiliate(url: str, store: str) -> str:
    tpl = affiliate_template(store)
    return tpl.replace("{url}", quote(url, safe="")) if tpl and url else url
