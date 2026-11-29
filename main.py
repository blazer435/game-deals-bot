import asyncio
import sqlite3
import os
import re
import time
import aiohttp
import difflib
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, 
    InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, CallbackQuery
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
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
    "палворлд": "Palworld", "фазмофобия": "Phasmophobia", "летал компани": "Lethal Company"
}

LAST_MANUAL_REFRESH = {}

class AddGameStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_price = State()
    waiting_for_wishlist = State()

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

def init_db():
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS tracked_games
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL, steam_app_id TEXT, buy_url TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0,
                       only_steam INTEGER DEFAULT 0, bonus_slots INTEGER DEFAULT 0, referred_by INTEGER, region TEXT DEFAULT 'by')''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sent_freebies (deal_id TEXT PRIMARY KEY)''')

    alter_queries = [
        "ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN bonus_slots INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referred_by INTEGER",
        "ALTER TABLE users ADD COLUMN region TEXT DEFAULT 'by'",
        "ALTER TABLE tracked_games ADD COLUMN steam_app_id TEXT",
        "ALTER TABLE tracked_games ADD COLUMN buy_url TEXT"
    ]
    for q in alter_queries:
        try:
            cursor.execute(q)
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()

def format_price(amount: float, region: str) -> str:
    reg = REGIONS.get(region, REGIONS.get("by"))
    symbol = reg.get("symbol", "$")
    if region in ("ru", "kz"):
        val = int(round(amount)) if amount >= 10 else round(amount, 2)
        return f"{val} {symbol}"
    return f"{round(amount, 2)}$"

def get_steam_header_url(steam_app_id: str) -> str:
    if not steam_app_id:
        return ""
    return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{steam_app_id}/header.jpg"

def normalize_game_title(raw_title: str) -> str:
    cleaned = re.sub(r'["\'«»“”]', '', raw_title).strip()
    lower_key = cleaned.lower()
    return ALIASES.get(lower_key, cleaned)

async def get_steam_region_price(session: aiohttp.ClientSession, steam_app_id: str, region: str = "by"):
    if not steam_app_id:
        return None, None
    url = "https://store.steampowered.com/api/appdetails"
    params = {"appids": str(steam_app_id), "cc": region, "l": "russian"}
    try:
        async with session.get(url, params=params, timeout=6) as resp:
            if resp.status == 200:
                data = await resp.json()
                app_data = data.get(str(steam_app_id), {})
                if app_data.get("success") and "data" in app_data:
                    game_info = app_data.get("data", {})
                    title = game_info.get("name")
                    price_overview = game_info.get("price_overview")
                    if price_overview:
                        return round(price_overview.get("final", 0) / 100.0, 2), title
                    if game_info.get("is_free"):
                        return 0.0, title
    except Exception as e:
        print(f"Ошибка Steam Store API ({steam_app_id}, {region}): {e}")
    return None, None

async def search_steam_fallback(session: aiohttp.ClientSession, search_title: str, region: str = "by"):
    url = "https://store.steampowered.com/api/storesearch"
    params = {"term": search_title, "l": "russian", "cc": region if region in ("ru", "kz") else "us"}
    try:
        async with session.get(url, params=params, timeout=6) as resp:
            if resp.status == 200:
                data = await resp.json()
                items = data.get("items", [])
                first_item = next(iter(items), None)
                if first_item:
                    app_id = str(first_item.get("id", ""))
                    name = first_item.get("name", search_title)
                    price, _ = await get_steam_region_price(session, app_id, region)
                    if price is not None:
                        link = f"https://store.steampowered.com/app/{app_id}/"
                        return f"steam_{app_id}", price, name, "Steam", app_id, None, link
    except Exception as e:
        print(f"Ошибка резервного поиска Steam: {e}")
    return None, None, None, None, None, None, None

async def search_game(title: str, only_steam: bool = False, region: str = "by"):
    search_title = normalize_game_title(title)
    
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        # 1. Ищем приоритетно в Steam через поиск
        try:
            url = "https://store.steampowered.com/api/storesearch"
            params = {"term": search_title, "l": "russian", "cc": region if region in ("ru", "kz") else "us"}
            async with session.get(url, params=params, timeout=8) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    items = data.get("items", [])
                    if items:
                        app_id = str(items[0].get("id", ""))
                        clean_title = items[0].get("name", search_title)
                        steam_price, _ = await get_steam_region_price(session, app_id, region)
                        
                        if steam_price is not None:
                            link = f"https://store.steampowered.com/app/{app_id}/"
                            return f"steam_{app_id}", steam_price, clean_title, "Steam", app_id, None, link
        except Exception as e:
            print(f"Ошибка поиска в Steam: {e}")

        # 2. Если в Steam не нашли, ищем в CheapShark
        url = "https://www.cheapshark.com/api/1.0/games"
        params = {"title": search_title, "limit": 25, "exact": 0}
        try:
            async with session.get(url, params=params, timeout=8) as response:
                data = await response.json() if response.status == 200 else []
                if not data:
                    return None, None, None, None, None, None, None

                best_matches = []
                search_clean = re.sub(r'[^a-zA-Zа-яА-Я0-9\s]', ' ', search_title.lower())
                search_words = set(search_clean.split())

                for game in data:
                    external_title = game.get('external', '')
                    ext_clean = re.sub(r'[^a-zA-Zа-яА-Я0-9\s]', ' ', external_title.lower())
                    game_words = set(ext_clean.split())

                    ratio = difflib.SequenceMatcher(None, search_clean.strip(), ext_clean.strip()).ratio()
                    words_match = len(search_words) > 0 and search_words.issubset(game_words)

                    if ratio >= 0.65 or words_match:
                        best_matches.append((ratio, len(external_title), game))

                if best_matches:
                    best_matches.sort(key=lambda item: (-item[0], item[1]))
                    target = best_matches[0][2]
                    game_id = target.get('gameID')
                    clean_title = target.get('external', search_title)
                    steam_app_id = target.get('steamAppID')
                    
                    deals_url = "https://www.cheapshark.com/api/1.0/games"
                    async with session.get(deals_url, params={"id": game_id}, timeout=8) as det_resp:
                        if det_resp.status == 200:
                            det_data = await det_resp.json()
                            deals = det_data.get("deals", [])
                            steam_price, _ = await get_steam_region_price(session, steam_app_id, region)
                            steam_link = f"https://store.steampowered.com/app/{steam_app_id}/" if steam_app_id else ""
                            
                            cheapest_ever_raw = det_data.get("cheapestPriceEver", {}).get("price")
                            cheapest_ever = float(cheapest_ever_raw) if (cheapest_ever_raw and region == "by") else None
                            
                            candidates = []
                            if steam_price is not None:
                                candidates.append((steam_price, "Steam", steam_link))
                                
                            if not only_steam:
                                for d in deals:
                                    store_id = str(d.get("storeID", ""))
                                    if store_id == "1" and steam_price is not None:
                                        continue
                                    candidates.append((float(d.get("price", 999)), STORES.get(store_id, "Магазин"), f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"))
                            elif steam_price is None:
                                for d in deals:
                                    if str(d.get("storeID")) == "1":
                                        candidates.append((float(d.get("price", 999)), "Steam", f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"))

                            if candidates:
                                best_price, best_store, best_link = min(candidates, key=lambda x: x[0])
                                return game_id, best_price, clean_title, best_store, steam_app_id, cheapest_ever, best_link

        except Exception as e:
            print(f"Ошибка запроса к CheapShark: {e}")
            
        return None, None, None, None, None, None, None

async def parse_steam_wishlist(profile_url: str, region: str = "by"):
    cleaned = profile_url.strip().rstrip("/")
    steam_id64 = None
    vanity = None

    match_profile = re.search(r"steamcommunity\.com/profiles/(\d+)", cleaned)
    match_id = re.search(r"steamcommunity\.com/id/([^/?#]+)", cleaned)

    if match_profile:
        steam_id64 = match_profile.group(1)
    elif match_id:
        vanity = match_id.group(1)
    elif cleaned.isdigit() and len(cleaned) >= 15:
        steam_id64 = cleaned
    else:
        vanity = cleaned

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        if not steam_id64 and vanity:
            try:
                async with session.get(f"https://steamcommunity.com/id/{vanity}/?xml=1", timeout=8) as resp:
                    if resp.status == 200:
                        xml_text = await resp.text()
                        m = re.search(r"<steamID64>(\d+)</steamID64>", xml_text)
                        if m:
                            steam_id64 = m.group(1)
            except Exception as e:
                print(f"Ошибка резолва профиля Steam: {e}")

        if not steam_id64:
            return None, "Не удалось определить профиль Steam. Проверь правильность ссылки."

        wishlist_url = f"https://api.steampowered.com/IWishlistService/GetWishlist/v1/?steamid={steam_id64}"
        try:
            async with session.get(wishlist_url, timeout=10) as resp:
                if resp.status != 200:
                    return None, "Не удалось получить список. Проверь, открыт ли профиль Steam (Настройки приватности -> Детали игры: Открыто)."
                
                data = await resp.json()
                items = data.get("response", {}).get("items", [])
                if not items:
                    return None, "Список желаемого пуст или закрыт настройками приватности Steam."

                games = []
                for idx, item in enumerate(items):
                    app_id = str(item.get("appid"))
                    priority = int(item.get("priority", idx + 1))
                    
                    game_name, game_price = f"App {app_id}", None
                    try:
                        async with session.get(f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc={region}&l=russian", timeout=5) as g_resp:
                            if g_resp.status == 200:
                                g_data = await g_resp.json()
                                app_data = g_data.get(app_id, {})
                                if app_data.get("success"):
                                    info = app_data.get("data", {})
                                    game_name = info.get("name", game_name)
                                    if info.get("price_overview"):
                                        game_price = round(info["price_overview"]["final"] / 100.0, 2)
                                    elif info.get("is_free"):
                                        game_price = 0.0
                    except Exception:
                        pass
                        
                    games.append((priority, app_id, game_name, game_price))

                games.sort(key=lambda item: item[0])
                return games, None
        except Exception as e:
            print(f"Ошибка загрузки вишлиста Steam: {e}")
            return None, "Ошибка при обращении к серверам Steam. Попробуй через минуту."

async def fetch_free_games():
    url = "https://www.cheapshark.com/api/1.0/deals"
    params = {"upperPrice": 0, "pageSize": 25}
    freebies = []
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params, timeout=8) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    seen_titles = set()
                    for deal in data:
                        normal_price = float(deal.get("normalPrice", 0))
                        sale_price = float(deal.get("salePrice", 0))
                        title = deal.get("title", "")
                        if sale_price == 0 and normal_price > 0 and title not in seen_titles:
                            seen_titles.add(title)
                            store_id = str(deal.get("storeID", ""))
                            store_name = STORES.get(store_id, f"Магазин #{store_id}")
                            deal_id = deal.get("dealID", "")
                            freebies.append({
                                "deal_id": deal_id, "title": title, "normal_price": normal_price,
                                "store": store_name, "url": f"https://www.cheapshark.com/redirect?dealID={deal_id}"
                            })
        except Exception as e:
            print(f"Ошибка получения раздач: {e}")
    return freebies

async def fetch_top_deals():
    url = "https://www.cheapshark.com/api/1.0/deals"
    params = {"onSale": 1, "steamRating": 80, "pageSize": 30, "sortBy": "Savings"}
    top_deals = []
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params, timeout=8) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    seen_titles = set()
                    for deal in data:
                        title = deal.get("title", "")
                        sale_price = float(deal.get("salePrice", 0))
                        normal_price = float(deal.get("normalPrice", 0))
                        savings = round(float(deal.get("savings", 0)))
                        steam_app_id = str(deal.get("steamAppID") or "")
                        if sale_price > 0 and savings >= 70 and title not in seen_titles:
                            seen_titles.add(title)
                            store_id = str(deal.get("storeID", ""))
                            store_name = STORES.get(store_id, f"Магазин #{store_id}")
                            deal_id = deal.get("dealID", "")
                            top_deals.append({
                                "title": title, "sale_price": sale_price, "normal_price": normal_price,
                                "savings": savings, "store": store_name, "steam_app_id": steam_app_id,
                                "url": f"https://www.cheapshark.com/redirect?dealID={deal_id}"
                            })
                            if len(top_deals) >= 6:
                                break
        except Exception as e:
            print(f"Ошибка получения топ-скидок: {e}")
    return top_deals

def get_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить игру"), KeyboardButton(text="📋 Мои игры")],
            [KeyboardButton(text="🔥 Топ скидок"), KeyboardButton(text="🎁 Раздачи (0$)")],
            [KeyboardButton(text="📥 Импорт Steam"), KeyboardButton(text="👥 Пригласить друга")],
            [KeyboardButton(text="⚙️ Магазины")]
        ], resize_keyboard=True
    )

def get_settings_keyboard(only_steam: int, region: str) -> InlineKeyboardMarkup:
    store_text = "🎮 Магазины: Только Steam" if only_steam else "🌐 Магазины: Все магазины"
    reg_info = REGIONS.get(region, REGIONS.get("by"))
    reg_text = f"🌍 Регион Steam: {reg_info.get('name')}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=store_text, callback_data="toggle_store")],
        [InlineKeyboardButton(text=reg_text, callback_data="cycle_region")]
    ])

async def send_game_card(target_chat_id: int, steam_app_id: str, caption: str, reply_markup=None):
    photo_url = get_steam_header_url(steam_app_id)
    if photo_url:
        try:
            await bot.send_photo(chat_id=target_chat_id, photo=photo_url, caption=caption, parse_mode="HTML", reply_markup=reply_markup)
            return
        except Exception:
            pass
    await bot.send_message(chat_id=target_chat_id, text=caption, parse_mode="HTML", reply_markup=reply_markup, disable_web_page_preview=True)

async def process_add_game(message: Message, user_id: int, game_title: str, target_price: float):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT is_premium, total_added, only_steam, COALESCE(bonus_slots, 0), COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    is_premium, total_added, only_steam_raw, bonus_slots, region = cursor.fetchone()
    only_steam = bool(only_steam_raw)
    max_active_slots = 3 + bonus_slots

    await message.answer(f"🔎 Ищу игру '<b>{game_title}</b>'...", parse_mode="HTML")
    game_id, current_price, clean_title, store_name, steam_app_id, cheapest_ever, buy_url = await search_game(
        game_title, only_steam=only_steam, region=region
    )

    if not game_id or current_price is None:
        conn.close()
        hint = " (включен фильтр <b>Только Steam</b>, попробуй переключить в разделе ⚙️ Магазины)" if only_steam else ""
        await message.answer(f"Игра не найдена{hint}. Попробуй написать название на английском.", parse_mode="HTML", reply_markup=get_main_menu())
        return

    curr_fmt = format_price(current_price, region)
    targ_fmt = format_price(target_price, region)

    cursor.execute("SELECT rowid FROM tracked_games WHERE user_id = ? AND game_id = ?", (user_id, str(game_id)))
    existing_row = cursor.fetchone()

    if existing_row:
        (existing_rowid,) = existing_row
        cursor.execute(
            "UPDATE tracked_games SET target_price = ?, current_price = ?, steam_app_id = ?, buy_url = ? WHERE rowid = ?",
            (target_price, current_price, str(steam_app_id) if steam_app_id else "", buy_url or "", existing_rowid)
        )
        conn.commit()
        conn.close()
        caption = (
            f"🔄 Игра <b>{clean_title}</b> уже была в твоём списке!\n"
            f"Обновил целевую цену на <b>{targ_fmt}</b> (сейчас: <b>{curr_fmt}</b> в {store_name})."
        )
        await send_game_card(message.chat.id, steam_app_id, caption, reply_markup=get_main_menu())
        return

    if not is_premium:
        cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
        (count,) = cursor.fetchone()
        if count >= max_active_slots:
            conn.close()
            await message.answer(
                f"🚫 У тебя заняты все слоты ({count} из {max_active_slots}).\n\n"
                "Удали игру в разделе 📋 Мои игры, пригласи друзей (+1 слот за друга, за 5 друзей — Премиум навсегда!) или купи Премиум безлимит за 100 Stars: /buy",
                parse_mode="HTML", reply_markup=get_main_menu()
            )
            return
        if total_added >= (10 + bonus_slots * 3):
            conn.close()
            await message.answer(
                "🚫 Ты исчерпал лимит бесплатных добавлений.\n\n"
                "Пригласи друзей (👥 Пригласить друга) или купи Премиум безлимит за 100 Stars: /buy",
                parse_mode="HTML", reply_markup=get_main_menu()
            )
            return

    history_note = ""
    if cheapest_ever is not None:
        hist_fmt = format_price(cheapest_ever, region)
        history_note = f"\n📉 Исторический минимум: {hist_fmt}"
        if target_price < cheapest_ever:
            history_note += " (ниже твоей цели, придётся подождать)"

    if current_price <= target_price:
        caption = (
            f"🔥 Ого! Игра {clean_title} уже стоит {curr_fmt} в {store_name} — дешевле твоей цели ({targ_fmt})!"
            f"{history_note}\n👉 <a href='{buy_url}'>Открыть в магазине</a>"
        )
    else:
        caption = (
            f"✅ Добавлено в отслеживание!\n"
            f"Игра: {clean_title}\n"
            f"Цена сейчас: {curr_fmt} ({store_name})\n"
            f"Твоя цель: {targ_fmt}"
            f"{history_note}"
        )

    await send_game_card(message.chat.id, steam_app_id, caption, reply_markup=get_main_menu())

    cursor.execute(
        "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, str(game_id), clean_title, target_price, current_price, str(steam_app_id) if steam_app_id else "", buy_url or "")
    )
    if not is_premium:
        cursor.execute("UPDATE users SET total_added = total_added + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

@dp.message(CommandStart())
async def start_cmd(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    is_new_user = cursor.fetchone() is None

    referrer_id = None
    if is_new_user and command.args and command.args.startswith("ref_"):
        try:
            possible_ref = int(command.args.replace("ref_", ""))
            if possible_ref != user_id:
                referrer_id = possible_ref
        except ValueError:
            pass

    cursor.execute("INSERT OR IGNORE INTO users (user_id, referred_by) VALUES (?, ?)", (user_id, referrer_id))

    if is_new_user and referrer_id:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (referrer_id,))
        cursor.execute("UPDATE users SET bonus_slots = COALESCE(bonus_slots, 0) + 1 WHERE user_id = ?", (referrer_id,))
        cursor.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (referrer_id,))
        (ref_total,) = cursor.fetchone()

        if ref_total >= 5:
            cursor.execute("UPDATE users SET is_premium = 1 WHERE user_id = ?", (referrer_id,))
            ref_msg = "🏆 <b>ПОЗДРАВЛЯЕМ!</b>\nПо твоей ссылке пришёл <b>5-й друг</b>!\nТебе автоматически активирован <b>БЕСПЛАТНЫЙ ПРЕМИУМ НАВСЕГДА</b> (безлимит игр)!"
        else:
            left = 5 - ref_total
            ref_msg = f"🎉 <b>По твоей ссылке пришёл новый друг!</b>\nТебе начислен <b>+1 бонусный слот</b> (всего друзей: {ref_total}/5 — до бесплатного Премиума осталось: {left})!"
        try:
            await bot.send_message(referrer_id, ref_msg, parse_mode="HTML")
        except Exception:
            pass

    cursor.execute("SELECT only_steam, COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    only_steam, region = cursor.fetchone()
    conn.commit()
    conn.close()

    text = (
        "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
        "Я слежу за ценами в <b>Steam (СНГ $, РФ ₽, Казахстан ₸)</b>, Epic Games, GOG и присылаю карточки игр со скидками и раздачами.\n\n"
        "👇 <b>Выбери действие в меню ниже</b> или отправь:\n"
        "<code>/add Ведьмак 3 10</code>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())
    await message.answer("Настройки магазинов и региона:", reply_markup=get_settings_keyboard(only_steam, region))

@dp.message(F.text == "➕ Добавить игру")
async def btn_add_start(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_title)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]])
    await message.answer("🎮 <b>Напиши название игры</b> (можно по-русски или сокращённо, например: <i>Ведьмак 3</i>, <i>Раст</i>, <i>Cyberpunk 2077</i>):", parse_mode="HTML", reply_markup=cancel_kb)

@dp.callback_query(F.data == "cancel_fsm")
async def cancel_fsm_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Действие отменено.")
    await callback.answer()

@dp.message(AddGameStates.waiting_for_title)
async def fsm_receive_title(message: Message, state: FSMContext):
    menu_items = ["📋 Мои игры", "🔥 Топ скидок", "🎁 Раздачи (0$)", "📥 Импорт Steam", "👥 Пригласить друга", "⚙️ Магазины"]
    if message.text.startswith("/") or message.text in menu_items:
        await state.clear()
        await message.answer("Добавление прервано. Выбери нужное действие в меню.", reply_markup=get_main_menu())
        return

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COALESCE(region, 'by') FROM users WHERE user_id = ?", (message.from_user.id,))
    row = cursor.fetchone()
    (region,) = row if row else ("by",)
    conn.close()

    reg_info = REGIONS.get(region, REGIONS.get("by"))
    symbol = reg_info.get("symbol", "$")
    example_price = "500" if region == "ru" else ("3000" if region == "kz" else "10")

    await state.update_data(game_title=message.text.strip())
    await state.set_state(AddGameStates.waiting_for_price)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]])
    await message.answer(f"💰 Отлично! Теперь введи <b>желаемую цену ({symbol})</b> для игры <b>{message.text.strip()}</b> (например: <code>{example_price}</code>):", parse_mode="HTML", reply_markup=cancel_kb)

@dp.message(AddGameStates.waiting_for_price)
async def fsm_receive_price(message: Message, state: FSMContext):
    try:
        cleaned_price = re.sub(r'[^\d.,]', '', message.text.strip()).replace(',', '.')
        target_price = float(cleaned_price)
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
        await message.answer("Неверный формат. Пример: <code>/add Cyberpunk 2077 15</code>\nИли нажми кнопку <b>➕ Добавить игру</b> в меню.", parse_mode="HTML")
        return

    try:
        _, *title_parts, raw_price = parts
        cleaned_price = re.sub(r'[^\d.,]', '', raw_price).replace(',', '.')
        target_price = float(cleaned_price)
        game_title = " ".join(title_parts)
        await process_add_game(message, message.from_user.id, game_title, target_price)
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")

@dp.message(Command("wishlist"))
@dp.message(F.text == "📥 Импорт Steam")
async def wishlist_start(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_wishlist)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]])
    await message.answer("📥 <b>Импорт списка желаемого (Wishlist) из Steam</b>\n\nОтправь ссылку на свой профиль Steam (например: <code>https://steamcommunity.com/id/username</code> или <code>https://steamcommunity.com/profiles/76561198000000000</code>).\n\n<i>⚠️ Важно: в настройках приватности Steam доступ к «Игровой информации» должен быть открыт для всех.</i>", parse_mode="HTML", reply_markup=cancel_kb)

@dp.message(AddGameStates.waiting_for_wishlist)
async def wishlist_process(message: Message, state: FSMContext):
    menu_items = ["➕ Добавить игру", "📋 Мои игры", "🔥 Топ скидок", "🎁 Раздачи (0$)", "👥 Пригласить друга", "⚙️ Магазины"]
    if message.text.startswith("/") or message.text in menu_items:
        await state.clear()
        await message.answer("Импорт прерван. Выбери нужное действие в меню.", reply_markup=get_main_menu())
        return

    profile_input = message.text.strip()
    await state.clear()
    user_id = message.from_user.id

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT is_premium, COALESCE(bonus_slots, 0), COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    is_premium, bonus_slots, region = cursor.fetchone()
    cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
    (current_count,) = cursor.fetchone()
    conn.close()

    await message.answer("⏳ Загружаю твой список желаемого из Steam...")
    wishlist_games, err = await parse_steam_wishlist(profile_input, region=region)

    if err:
        await message.answer(f"❌ {err}", parse_mode="HTML", reply_markup=get_main_menu())
        return
    if not wishlist_games:
        await message.answer("В твоём списке желаемого Steam пока нет игр.", reply_markup=get_main_menu())
        return

    max_slots = 999 if is_premium else (3 + bonus_slots)
    available_slots = max(0, max_slots - current_count)

    if available_slots == 0:
        await message.answer(f"🚫 У тебя найдено <b>{len(wishlist_games)}</b> игр в вишлисте, но все слоты ({current_count}/{max_slots}) уже заняты!\n\nОсвободи место в <b>📋 Мои игры</b>, пригласи 5 друзей (Премиум бесплатно!) или оформи Премиум безлимит за 100 Stars: /buy", parse_mode="HTML", reply_markup=get_main_menu())
        return

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    added_list = []

    for _, app_id, name, price in wishlist_games:
        if len(added_list) >= available_slots:
            break
        game_id = f"steam_{app_id}"
        cursor.execute("SELECT rowid FROM tracked_games WHERE user_id = ? AND steam_app_id = ?", (user_id, app_id))
        if cursor.fetchone():
            continue

        curr_p = price if price is not None else 0.0
        target_p = round(curr_p * 0.8, 2) if curr_p > 0 else 0.0
        buy_url = f"https://store.steampowered.com/app/{app_id}/"

        cursor.execute("INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url) VALUES (?, ?, ?, ?, ?, ?, ?)", (user_id, game_id, name, target_p, curr_p, app_id, buy_url))
        added_list.append((name, curr_p, target_p))

    if not is_premium and added_list:
        cursor.execute("UPDATE users SET total_added = total_added + ? WHERE user_id = ?", (len(added_list), user_id))
    conn.commit()
    conn.close()

    if not added_list:
        await message.answer("Все подходящие игры из вишлиста уже добавлены в твой список!", reply_markup=get_main_menu())
        return

    text = f"✅ Импортировано игр из Steam: {len(added_list)} (цель выставлена на -20% от текущей цены):\n\n"
    for name, curr_p, target_p in added_list:
        text += f"• {name} — сейчас {format_price(curr_p, region)} → цель {format_price(target_p, region)}\n"

    remaining = len(wishlist_games) - len(added_list)
    if not is_premium and remaining > 0:
        text += f"\n🔒 В вишлисте осталось ещё {remaining} игр.\nХочешь импортировать весь список без ограничений? Активируй Премиум за 100 Stars: /buy"
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())

async def build_games_list_view(user_id: int):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    (region,) = row if row else ("by",)
    cursor.execute("SELECT rowid, game_name, target_price, current_price, buy_url FROM tracked_games WHERE user_id = ?", (user_id,))
    games = cursor.fetchall()
    conn.close()

    if not games:
        return None, None

    text = "📋 Твои отслеживаемые игры:\n\n"
    buttons = [[InlineKeyboardButton(text="🔄 Проверить цены сейчас", callback_data="refresh_prices")]]
    for rowid, name, target_p, curr_p, buy_url in games:
        curr_fmt = format_price(curr_p, region)
        targ_fmt = format_price(target_p, region)
        link_part = f" — <a href='{buy_url}'>Магазин</a>" if buy_url else ""
        text += f"• {name}{link_part}\n   Цель: {targ_fmt} | Сейчас: {curr_fmt}\n\n"
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {name[:22]}", callback_data=f"del_{rowid}")])
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)

@dp.message(Command("list"))
@dp.message(F.text == "📋 Мои игры")
async def list_games(message: Message):
    text, kb = await build_games_list_view(message.from_user.id)
    if not text:
        await message.answer("У тебя пока нет отслеживаемых игр. Нажми ➕ Добавить игру или 📥 Импорт Steam!", parse_mode="HTML", reply_markup=get_main_menu())
        return
    await message.answer(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)

@dp.callback_query(F.data == "refresh_prices")
async def refresh_prices_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    now = time.time()
    last_ts = LAST_MANUAL_REFRESH.get(user_id, 0)
    
    if now - last_ts < 60:
        wait_sec = int(60 - (now - last_ts))
        await callback.answer(f"⏳ Подожди ещё {wait_sec} сек. перед следующим обновлением.", show_alert=True)
        return
        
    LAST_MANUAL_REFRESH[user_id] = now
    await callback.answer("🔄 Обновляю цены...")
    
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT only_steam, COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    only_steam_raw, region = row if row else (0, "by")
    only_steam = bool(only_steam_raw)
    
    cursor.execute("SELECT rowid, game_id, game_name, target_price, current_price, steam_app_id FROM tracked_games WHERE user_id = ?", (user_id,))
    games = cursor.fetchall()
    updated_count = 0
    
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for rowid, game_id, game_name, target_price, last_price, steam_app_id in games:
            try:
                candidates = []
                if str(game_id).startswith("steam_"):
                    s_price, _ = await get_steam_region_price(session, steam_app_id, region)
                    if s_price is not None:
                        candidates.append((s_price, "Steam", f"https://store.steampowered.com/app/{steam_app_id}/"))
                else:
                    async with session.get("https://www.cheapshark.com/api/1.0/games", params={"id": game_id}, timeout=8) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            deals = data.get("deals", [])
                            if not steam_app_id:
                                steam_app_id = data.get("info", {}).get("steamAppID")
                            
                            s_price, _ = await get_steam_region_price(session, steam_app_id, region)
                            s_link = f"https://store.steampowered.com/app/{steam_app_id}/" if steam_app_id else ""
                            
                            if region in ("ru", "kz"):
                                if s_price is not None:
                                    candidates.append((s_price, "Steam", s_link))
                            else:
                                if s_price is not None:
                                    candidates.append((s_price, "Steam", s_link))
                                
                                if not only_steam:
                                    for d in deals:
                                        s_id = str(d.get("storeID", ""))
                                        if s_id == "1" and s_price is not None:
                                            continue
                                        candidates.append((float(d.get("price", 999)), STORES.get(s_id, "Магазин"), f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"))
                                elif s_price is None:
                                    for d in deals:
                                        if str(d.get("storeID")) == "1":
                                            candidates.append((float(d.get("price", 999)), "Steam", f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"))
                
                if candidates:
                    new_price, store_name, buy_link = min(candidates, key=lambda x: x[0])
                    cursor.execute("UPDATE tracked_games SET current_price = ?, buy_url = ? WHERE rowid = ?", (new_price, buy_link, rowid))
                    updated_count += 1
                    
                    if new_price <= target_price and new_price < last_price:
                        caption = (
                            f"🔥 СКИДКА!\n"
                            f"Игра: {game_name} ({store_name})\n"
                            f"Цена упала до: {format_price(new_price, region)} (цель: {format_price(target_price, region)})\n"
                            f"👉 <a href='{buy_link}'>Забрать по скидке</a>"
                        )
                        await send_game_card(user_id, steam_app_id, caption)
            except Exception as e:
                print(f"Ошибка ручного обновления {game_name}: {e}")
                
    conn.commit()
    conn.close()

    text, kb = await build_games_list_view(user_id)
    if text:
        try:
            await callback.message.edit_text(text + f"✅ Цены обновлены ({updated_count} игр)", parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
        except Exception:
            pass

@dp.callback_query(F.data.startswith("del_"))
async def delete_game_callback(callback: CallbackQuery):
    _, rowid_str = callback.data.split("_", 1)
    rowid = int(rowid_str)
    user_id = callback.from_user.id

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (rowid, user_id))
    conn.commit()
    conn.close()

    await callback.answer("Игра удалена ✅")
    text, kb = await build_games_list_view(user_id)
    if not text:
        await callback.message.edit_text("Список отслеживаемых игр пуст.")
        return
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)

@dp.message(Command("remove"))
async def remove_game(message: Message):
    try:
        _, raw_id = message.text.split(maxsplit=1)
        game_id = int(raw_id)
        conn = sqlite3.connect('games.db')
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (game_id, message.from_user.id))
        conn.commit()
        conn.close()
        await message.answer("Игра удалена из списка.")
    except ValueError:
        await message.answer("Используй кнопки в разделе 📋 Мои игры или команду /remove ID", parse_mode="HTML")

@dp.message(Command("top"))
@dp.message(F.text == "🔥 Топ скидок")
async def top_deals_cmd(message: Message):
    await message.answer("🔥 Собираю самые жирные скидки на игры с высоким рейтингом...")
    deals = await fetch_top_deals()
    if not deals:
        await message.answer("Не удалось загрузить подборку. Попробуй через минуту.")
        return

    text = "🔥 Топ скидок дня (рейтинг Steam 80%+):\n\n"
    buttons = []
    for d in deals:
        title = d.get("title", "")
        sale_p = d.get("sale_price", 0)
        norm_p = d.get("normal_price", 0)
        savings = d.get("savings", 0)
        store = d.get("store", "")
        url = d.get("url", "")
        text += (
            f"🎮 {title} (-{savings}%)\n"
            f"   Цена: {sale_p}$ (было {norm_p}$) ({store}) — <a href='{url}'>Открыть</a>\n\n"
        )
        short_title = title[:24]
        buttons.append([InlineKeyboardButton(text=f"➕ Следить: {short_title}", callback_data=f"qadd:{short_title}")])
    
    text += "Нажми на кнопку под списком, чтобы сразу добавить игру в отслеживание!"
    await message.answer(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), disable_web_page_preview=True)

@dp.callback_query(F.data.startswith("qadd:"))
async def quick_add_from_top_callback(callback: CallbackQuery):
    _, game_title = callback.data.split(":", 1)
    user_id = callback.from_user.id

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    (region,) = row if row else ("by",)
    conn.close()

    await callback.answer(f"Добавляю «{game_title}»...")
    _, current_price, clean_title, _, _, _, _ = await search_game(game_title, only_steam=False, region=region)
    if current_price is None:
        await callback.message.answer(f"Не удалось быстро добавить {game_title}. Попробуй через ➕ Добавить игру.")
        return

    target_price = round(current_price * 0.85, 2) if current_price > 0 else 0.0
    await process_add_game(callback.message, user_id, clean_title or game_title, target_price)

@dp.message(Command("free"))
@dp.message(F.text == "🎁 Раздачи (0$)")
async def free_games_cmd(message: Message):
    await message.answer("🔎 Проверяю актуальные бесплатные раздачи в магазинах...")
    freebies = await fetch_free_games()
    if not freebies:
        await message.answer("Сейчас нет активных раздач платных игр за 0$. Как только появится новая — я сразу пришлю уведомление!")
        return

    text = "🎁 Актуальные бесплатные раздачи (0$):\n\n"
    for item in freebies[:10]:
        text += (
            f"• {item.get('title')} (обычно {item.get('normal_price')}$)\n"
            f"  Магазин: {item.get('store')} — <a href='{item.get('url')}'>Забрать бесплатно</a>\n\n"
        )
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)

@dp.message(Command("ref"))
@dp.message(F.text == "👥 Пригласить друга")
async def referral_cmd(message: Message):
    user_id = message.from_user.id
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,))
    (invited_count,) = cursor.fetchone()
    cursor.execute("SELECT COALESCE(bonus_slots, 0), is_premium FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    bonus_slots, is_premium = row if row else (0, 0)
    conn.close()

    share_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📤 Отправить ссылку другу",
            switch_inline_query=f"\nЛови крутого бота, который отслеживает скидки в Steam и раздачи в Epic Games! 👇\n{ref_link}"
        )]
    ])

    status_line = (
        "👑 Статус: Премиум активирован (безлимит слотов)" if is_premium
        else f"🎁 Бонусных слотов: +{bonus_slots} (доступно: {3 + bonus_slots} | до Премиума: {max(0, 5 - invited_count)} др.)"
    )

    text = (
        "👥 Приглашай друзей — получай слоты и Премиум!\n\n"
        "• За каждого друга: +1 слот навсегда\n"
        "• За 5 друзей: БЕСПЛАТНЫЙ ПРЕМИУМ НАВСЕГДА (безлимит игр)\n\n"
        f"👤 Приглашено друзей: {invited_count}\n"
        f"{status_line}\n\n"
        f"🔗 Твоя ссылка:\n{ref_link}"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=share_kb)

@dp.message(Command("store"))
@dp.message(F.text == "⚙️ Магазины")
async def store_cmd(message: Message):
    user_id = message.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam, COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    only_steam, region = cursor.fetchone()
    conn.commit()
    conn.close()

    reg_name = REGIONS.get(region, REGIONS.get("by")).get("name")
    mode_text = "только в Steam" if only_steam else "во всех магазинах (Steam, Epic, GOG и др.)"
    
    await message.answer(
        f"⚙️ Настройки поиска:\n"
        f"• Источники: {mode_text}\n"
        f"• Регион Steam: {reg_name}\n\n"
        "Нажми кнопки ниже, чтобы изменить параметры:",
        parse_mode="HTML",
        reply_markup=get_settings_keyboard(only_steam, region)
    )

@dp.callback_query(F.data == "toggle_store")
async def toggle_store_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam, COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    current_mode, region = cursor.fetchone()
    new_mode = 0 if current_mode else 1
    cursor.execute("UPDATE users SET only_steam = ? WHERE user_id = ?", (new_mode, user_id))
    conn.commit()
    conn.close()

    status = "Теперь ищу ТОЛЬКО в Steam 🎮" if new_mode else "Теперь ищу ВО ВСЕХ магазинах 🌐"
    await callback.answer(status, show_alert=False)
    await callback.message.edit_reply_markup(reply_markup=get_settings_keyboard(new_mode, region))

@dp.callback_query(F.data == "cycle_region")
async def cycle_region_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam, COALESCE(region, 'by') FROM users WHERE user_id = ?", (user_id,))
    only_steam, current_region = cursor.fetchone()
    
    next_map = {"by": "ru", "ru": "kz", "kz": "by"}
    new_region = next_map.get(current_region, "by")
    cursor.execute("UPDATE users SET region = ? WHERE user_id = ?", (new_region, user_id))
    conn.commit()
    conn.close()

    reg_name = REGIONS.get(new_region, REGIONS.get("by")).get("name")
    await callback.answer(f"Выбран регион: {reg_name}", show_alert=False)
    await callback.message.edit_reply_markup(reply_markup=get_settings_keyboard(only_steam, new_region))

@dp.message(Command("buy"))
async def buy_premium(message: Message):
    prices = [LabeledPrice(label="Premium доступ", amount=100)]
    await bot.send_invoice(
        chat_id=message.chat.id, title="Премиум-доступ",
        description="Безлимитное добавление игр и полный импорт вишлиста Steam",
        payload="premium_100", provider_token="", currency="XTR", prices=prices
    )

@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (message.from_user.id,))
    cursor.execute("UPDATE users SET is_premium = 1 WHERE user_id = ?", (message.from_user.id,))
    conn.commit()
    conn.close()
    await message.answer("🎉 Оплата прошла успешно!\nТеперь у тебя Премиум-доступ. Все лимиты сняты!", parse_mode="HTML")

async def check_prices():
    print("Проверяю цены и бесплатные раздачи...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    freebies = await fetch_free_games()
    if freebies:
        cursor.execute("SELECT user_id FROM users")
        all_users = [uid for (uid,) in cursor.fetchall()]
        for item in freebies:
            deal_id = item.get("deal_id")
            cursor.execute("SELECT deal_id FROM sent_freebies WHERE deal_id = ?", (deal_id,))
            if not cursor.fetchone():
                cursor.execute("INSERT INTO sent_freebies (deal_id) VALUES (?)", (deal_id,))
                msg_text = (
                    f"🎁 ХАЛЯВА! Новая бесплатная раздача!\n\n"
                    f"Игра: {item.get('title')} (обычно {item.get('normal_price')}$)\n"
                    f"Магазин: {item.get('store')}\n"
                    f"👉 <a href='{item.get('url')}'>Забрать за 0$</a>"
                )
                for uid in all_users:
                    try:
                        await bot.send_message(uid, msg_text, parse_mode="HTML", disable_web_page_preview=True)
                    except Exception:
                        pass

    cursor.execute('''SELECT t.rowid, t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, t.steam_app_id,
                      COALESCE(u.only_steam, 0), COALESCE(u.region, 'by')
                      FROM tracked_games t LEFT JOIN users u ON t.user_id = u.user_id''')
    games = cursor.fetchall()

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for rowid, user_id, game_id, game_name, target_price, last_price, steam_app_id, only_steam, region in games:
            try:
                candidates = []
                if str(game_id).startswith("steam_"):
                    steam_price, _ = await get_steam_region_price(session, steam_app_id, region)
                    if steam_price is not None:
                        candidates.append((steam_price, "Steam", f"https://store.steampowered.com/app/{steam_app_id}/"))
                else:
                    url = "https://www.cheapshark.com/api/1.0/games"
                    params = {"id": game_id}
                    async with session.get(url, params=params, timeout=8) as response:
                        if response.status == 200:
                            data = await response.json()
                            deals = data.get("deals", [])
                            if not steam_app_id:
                                steam_app_id = data.get("info", {}).get("steamAppID")
                            
                            steam_price, _ = await get_steam_region_price(session, steam_app_id, region)
                            steam_link = f"https://store.steampowered.com/app/{steam_app_id}/" if steam_app_id else ""
                            
                            if region in ("ru", "kz"):
                                if steam_price is not None:
                                    candidates.append((steam_price, "Steam", steam_link))
                            else:
                                if steam_price is not None:
                                    candidates.append((steam_price, "Steam", steam_link))
                                
                                if not only_steam:
                                    for d in deals:
                                        store_id = str(d.get("storeID", ""))
                                        if store_id == "1" and steam_price is not None:
                                            continue
                                        price = float(d.get("price", 999))
                                        store_name = STORES.get(store_id, "онлайн-магазине")
                                        link = f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"
                                        candidates.append((price, store_name, link))
                                elif steam_price is None:
                                    for d in deals:
                                        if str(d.get("storeID")) == "1":
                                            link = f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"
                                            candidates.append((float(d.get("price", 999)), "Steam", link))

                if candidates:
                    new_price, store_name, buy_link = min(candidates, key=lambda x: x[0])
                    cursor.execute("UPDATE tracked_games SET current_price = ?, buy_url = ? WHERE rowid = ?", (new_price, buy_link, rowid))
                    
                    if new_price <= target_price and new_price < last_price:
                        new_fmt = format_price(new_price, region)
                        targ_fmt = format_price(target_price, region)
                        
                        share_kb = InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(
                                text="📢 Позвать друга в кооп",
                                switch_inline_query=f"\nСмотри, на {game_name} сейчас скидка — стоит всего {new_fmt} в {store_name}!"
                            )]
                        ])
                        
                        caption = (
                            f"🔥 СКИДКА!\n"
                            f"Игра: {game_name}\n"
                            f"Магазин: {store_name}\n"
                            f"Цена упала до: {new_fmt} (твоя цель: {targ_fmt})\n"
                            f"👉 <a href='{buy_link}'>Забрать по скидке</a>"
                        )
                        await send_game_card(user_id, steam_app_id, caption, reply_markup=share_kb)
            except Exception as e:
                print(f"Ошибка при проверке {game_name}: {e}")

    conn.commit()
    conn.close()

async def main():
    init_db()
    await start_web_server()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_prices, 'interval', seconds=7200)
    scheduler.start()
    print("Бот запущен и работает!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
