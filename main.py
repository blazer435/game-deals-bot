import asyncio
import sqlite3
import os
import re
import aiohttp
import difflib
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    LabeledPrice,
    PreCheckoutQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    CallbackQuery
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

HEADERS = {
    "User-Agent": "LoviSkidkuBot/1.0 (Telegram Bot)"
}

STORES = {
    "1": "Steam",
    "2": "GamersGate",
    "3": "GreenManGaming",
    "7": "GOG",
    "8": "Origin / EA App",
    "11": "Humble Store",
    "13": "Ubisoft Store",
    "15": "Fanatical",
    "21": "WinGameStore",
    "23": "GameBillet",
    "24": "Voidu",
    "25": "Epic Games Store",
    "27": "Gamesplanet",
    "28": "Gamesload",
    "29": "2Game",
    "30": "IndieGala",
    "31": "Blizzard Shop",
    "33": "DLGamer",
    "34": "Noctre",
    "35": "DreamGame"
}

ALIASES = {
    "раст": "Rust",
    "гта 5": "Grand Theft Auto V",
    "гта5": "Grand Theft Auto V",
    "gta 5": "Grand Theft Auto V",
    "gta5": "Grand Theft Auto V",
    "ведьмак 3": "The Witcher 3: Wild Hunt",
    "ведьмак": "The Witcher 3: Wild Hunt",
    "witcher 3": "The Witcher 3: Wild Hunt",
    "киберпанк": "Cyberpunk 2077",
    "киберпанк 2077": "Cyberpunk 2077",
    "рдр 2": "Red Dead Redemption 2",
    "рдр2": "Red Dead Redemption 2",
    "rdr 2": "Red Dead Redemption 2",
    "rdr2": "Red Dead Redemption 2",
    "элден ринг": "Elden Ring",
    "дарк соулс 3": "Dark Souls III",
    "скайрим": "The Elder Scrolls V: Skyrim",
    "фоллаут 4": "Fallout 4",
    "метро исход": "Metro Exodus",
    "сталкер": "S.T.A.L.K.E.R.: Shadow of Chernobyl",
    "дум": "DOOM",
    "дум этернал": "DOOM Eternal",
    "террария": "Terraria",
    "майнкрафт": "Minecraft",
    "дейз": "DayZ",
    "дейзи": "DayZ",
    "арк": "ARK: Survival Evolved",
    "пабг": "PUBG: BATTLEGROUNDS",
    "радуга": "Tom Clancy's Rainbow Six Siege",
    "фифа": "EA SPORTS FC",
    "хогвартс": "Hogwarts Legacy",
    "человек паук": "Marvel's Spider-Man Remastered",
    "год оф вар": "God of War",
    "ласт оф ас": "The Last of Us Part I",
    "одни из нас": "The Last of Us Part I",
    "балдурс гейт 3": "Baldur's Gate 3",
    "бг3": "Baldur's Gate 3",
    "bg3": "Baldur's Gate 3",
    "хэллдайверс 2": "HELLDIVERS 2",
    "палворлд": "Palworld",
    "фазмофобия": "Phasmophobia",
    "летал компани": "Lethal Company"
}


# --- СОСТОЯНИЯ (FSM) ДЛЯ ПОШАГОВОГО ДОБАВЛЕНИЯ ИГРЫ ---
class AddGameStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_price = State()


# --- ВЕБ-СЕРВЕР ДЛЯ RENDER ---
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


# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS tracked_games
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL, steam_app_id TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0,
                       only_steam INTEGER DEFAULT 0, bonus_slots INTEGER DEFAULT 0, referred_by INTEGER)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sent_freebies
                      (deal_id TEXT PRIMARY KEY)''')

    alter_queries = [
        "ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN bonus_slots INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referred_by INTEGER",
        "ALTER TABLE tracked_games ADD COLUMN steam_app_id TEXT"
    ]
    for q in alter_queries:
        try:
            cursor.execute(q)
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()


# --- НОРМАЛИЗАЦИЯ НАЗВАНИЯ ---
def normalize_game_title(raw_title: str) -> str:
    cleaned = re.sub(r'["\'«»“”]', '', raw_title).strip()
    lower_key = cleaned.lower()
    return ALIASES.get(lower_key, cleaned)


# --- ПОЛУЧЕНИЕ ТОЧНОЙ РЕГИОНАЛЬНОЙ ЦЕНЫ STEAM (СНГ, USD, cc=by) ---
async def get_steam_cis_price(session: aiohttp.ClientSession, steam_app_id: str):
    if not steam_app_id:
        return None
    url = "https://store.steampowered.com/api/appdetails"
    params = {"appids": str(steam_app_id), "cc": "by", "l": "russian"}
    try:
        async with session.get(url, params=params, timeout=6) as resp:
            if resp.status == 200:
                data = await resp.json()
                app_data = data.get(str(steam_app_id), {})
                if app_data.get("success") and "data" in app_data:
                    game_info = app_data.get("data", {})
                    price_overview = game_info.get("price_overview")
                    if price_overview:
                        return round(price_overview.get("final", 0) / 100.0, 2)
                    if game_info.get("is_free"):
                        return 0.0
    except Exception as e:
        print(f"Ошибка Steam Store API для {steam_app_id}: {e}")
    return None


# --- РЕЗЕРВНЫЙ ПОИСК НАПРЯМУЮ В STEAM ---
async def search_steam_fallback(session: aiohttp.ClientSession, search_title: str):
    url = "https://store.steampowered.com/api/storesearch/"
    params = {"term": search_title, "l": "russian", "cc": "by"}
    try:
        async with session.get(url, params=params, timeout=6) as resp:
            if resp.status == 200:
                data = await resp.json()
                items = data.get("items", [])
                if items:
                    first_item = items[0]
                    app_id = str(first_item.get("id", ""))
                    name = first_item.get("name", search_title)
                    price = await get_steam_cis_price(session, app_id)
                    if price is not None:
                        return f"steam_{app_id}", price, name, "Steam", app_id, None
    except Exception as e:
        print(f"Ошибка резервного поиска Steam: {e}")
    return None, None, None, None, None, None


# --- ПОИСК ИГРЫ + ИСТОРИЧЕСКИЙ МИНИМУМ + РЕГИОНАЛЬНЫЕ ЦЕНЫ ---
async def search_game(title: str, only_steam: bool = False):
    search_title = normalize_game_title(title)
    url = "https://www.cheapshark.com/api/1.0/games"
    params = {"title": search_title, "limit": 25}

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params, timeout=8) as response:
                data = await response.json() if response.status == 200 else []

                if not data:
                    return await search_steam_fallback(session, search_title)

                best_matches = []
                search_clean = re.sub(r'[^a-zA-Zа-яА-Я0-9\s]', ' ', search_title.lower())
                search_words = set(search_clean.split())

                for game in data:
                    external_title = game.get('external', '')
                    ext_clean = re.sub(r'[^a-zA-Zа-яА-Я0-9\s]', ' ', external_title.lower())
                    game_words = set(ext_clean.split())

                    ratio = difflib.SequenceMatcher(None, search_clean.strip(), ext_clean.strip()).ratio()
                    words_match = len(search_words) > 0 and search_words.issubset(game_words)

                    if ratio >= 0.72 or words_match:
                        best_matches.append((ratio, len(external_title), game))

                if not best_matches:
                    return await search_steam_fallback(session, search_title)

                best_matches.sort(key=lambda item: (-item[0], item[1]))
                target = best_matches[0][2]

                game_id = target.get('gameID')
                clean_title = target.get('external', search_title)
                steam_app_id = target.get('steamAppID')

                details_url = "https://www.cheapshark.com/api/1.0/games"
                async with session.get(details_url, params={"id": game_id}, timeout=8) as det_resp:
                    if det_resp.status == 200:
                        det_data = await det_resp.json()
                        deals = det_data.get("deals", [])
                        cheapest_ever_raw = det_data.get("cheapestPriceEver", {}).get("price")
                        cheapest_ever = float(cheapest_ever_raw) if cheapest_ever_raw else None

                        if not steam_app_id:
                            steam_app_id = det_data.get("info", {}).get("steamAppID")

                        steam_cis_price = await get_steam_cis_price(session, steam_app_id)

                        candidates = []
                        if steam_cis_price is not None:
                            candidates.append((steam_cis_price, "Steam"))

                        if not only_steam:
                            for d in deals:
                                store_id = str(d.get("storeID", ""))
                                if store_id == "1" and steam_cis_price is not None:
                                    continue
                                price = float(d.get("price", 999))
                                store_name = STORES.get(store_id, f"Магазин #{store_id}")
                                candidates.append((price, store_name))
                        elif steam_cis_price is None:
                            for d in deals:
                                if str(d.get("storeID")) == "1":
                                    candidates.append((float(d.get("price", 999)), "Steam"))

                        if candidates:
                            best_price, best_store = min(candidates, key=lambda x: x[0])
                            return game_id, best_price, clean_title, best_store, steam_app_id, cheapest_ever

                return await search_steam_fallback(session, search_title)
        except Exception as e:
            print(f"Ошибка запроса к API: {e}")
            return await search_steam_fallback(session, search_title)


# --- ПОЛУЧЕНИЕ БЕСПЛАТНЫХ РАЗДАЧ (0$) ---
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
                                "deal_id": deal_id,
                                "title": title,
                                "normal_price": normal_price,
                                "store": store_name,
                                "url": f"https://www.cheapshark.com/redirect?dealID={deal_id}"
                            })
        except Exception as e:
            print(f"Ошибка получения раздач: {e}")
    return freebies


# --- ПОЛУЧЕНИЕ ТОП СКИДОК ДНЯ ---
async def fetch_top_deals():
    url = "https://www.cheapshark.com/api/1.0/deals"
    params = {
        "onSale": 1,
        "steamRating": 80,
        "pageSize": 30,
        "sortBy": "Savings"
    }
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
                        if sale_price > 0 and savings >= 70 and title not in seen_titles:
                            seen_titles.add(title)
                            store_id = str(deal.get("storeID", ""))
                            store_name = STORES.get(store_id, f"Магазин #{store_id}")
                            deal_id = deal.get("dealID", "")
                            top_deals.append({
                                "title": title,
                                "sale_price": sale_price,
                                "normal_price": normal_price,
                                "savings": savings,
                                "store": store_name,
                                "url": f"https://www.cheapshark.com/redirect?dealID={deal_id}"
                            })
                            if len(top_deals) >= 7:
                                break
        except Exception as e:
            print(f"Ошибка получения топ-скидок: {e}")
    return top_deals


# --- КЛАВИАТУРЫ ---
def get_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить игру"), KeyboardButton(text="📋 Мои игры")],
            [KeyboardButton(text="🔥 Топ скидок"), KeyboardButton(text="🎁 Раздачи (0$)")],
            [KeyboardButton(text="👥 Пригласить друга"), KeyboardButton(text="⚙️ Магазины")]
        ],
        resize_keyboard=True
    )


def get_store_keyboard(only_steam: int) -> InlineKeyboardMarkup:
    btn_text = "🎮 Режим: Только Steam (нажми, чтобы сменить)" if only_steam else "🌐 Режим: Все магазины (нажми, чтобы сменить)"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=btn_text, callback_data="toggle_store")]
    ])


# --- ОБЩАЯ ЛОГИКА СОХРАНЕНИЯ ИГРЫ ---
async def process_add_game(message: Message, user_id: int, game_title: str, target_price: float):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT is_premium, total_added, only_steam, COALESCE(bonus_slots, 0) FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    is_premium = user[0]
    total_added = user[1]
    only_steam = bool(user[2])
    bonus_slots = user[3]
    max_active_slots = 3 + bonus_slots

    await message.answer(f"🔎 Ищу игру '<b>{game_title}</b>'...", parse_mode="HTML")
    game_id, current_price, clean_title, store_name, steam_app_id, cheapest_ever = await search_game(game_title, only_steam=only_steam)

    if not game_id or current_price is None:
        conn.close()
        hint = " (включен фильтр <b>Только Steam</b>, попробуй переключить в разделе ⚙️ Магазины)" if only_steam else ""
        await message.answer(f"Игра не найдена{hint}. Попробуй написать название на английском.", parse_mode="HTML", reply_markup=get_main_menu())
        return

    cursor.execute("SELECT rowid FROM tracked_games WHERE user_id = ? AND game_id = ?", (user_id, str(game_id)))
    existing = cursor.fetchone()

    if existing:
        cursor.execute(
            "UPDATE tracked_games SET target_price = ?, current_price = ?, steam_app_id = ? WHERE rowid = ?",
            (target_price, current_price, str(steam_app_id) if steam_app_id else "", existing[0])
        )
        conn.commit()
        conn.close()
        await message.answer(
            f"🔄 Игра <b>{clean_title}</b> уже была в твоём списке!\n"
            f"Обновил целевую цену на <b>{target_price}$</b> (сейчас: <b>{current_price}$</b> в {store_name}).",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )
        return

    if not is_premium:
        cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
        count = cursor.fetchone()[0]
        if count >= max_active_slots:
            conn.close()
            await message.answer(
                f"🚫 <b>У тебя заняты все слоты ({count} из {max_active_slots}).</b>\n\n"
                "Удали игру в разделе <b>📋 Мои игры</b>, пригласи друга (+1 слот за друга в разделе <b>👥 Пригласить друга</b>) или купи Премиум безлимит за 100 Stars: /buy",
                parse_mode="HTML",
                reply_markup=get_main_menu()
            )
            return

        if total_added >= (10 + bonus_slots * 3):
            conn.close()
            await message.answer(
                "🚫 <b>Ты исчерпал лимит бесплатных добавлений.</b>\n\n"
                "Пригласи друзей (<b>👥 Пригласить друга</b>) или купи Премиум безлимит за 100 Stars: /buy",
                parse_mode="HTML",
                reply_markup=get_main_menu()
            )
            return

    history_note = ""
    if cheapest_ever is not None:
        history_note = f"\n📉 Исторический минимум цены: <b>{cheapest_ever}$</b>"
        if target_price < cheapest_ever:
            history_note += " <i>(ниже твоей цели, возможно, придётся долго ждать)</i>"

    if current_price <= target_price:
        await message.answer(
            f"🔥 <b>Ого!</b> Игра <b>{clean_title}</b> уже стоит <b>{current_price}$</b> в <b>{store_name}</b> — это дешевле твоей цели ({target_price}$)!"
            f"{history_note}\nСоветую брать прямо сейчас!",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )
    else:
        await message.answer(
            f"✅ <b>Добавлено в отслеживание!</b>\n"
            f"Игра: <b>{clean_title}</b>\n"
            f"Лучшая цена сейчас: <b>{current_price}$</b> ({store_name})\n"
            f"Твоя цель: <b>{target_price}$</b>"
            f"{history_note}",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )

    cursor.execute(
        "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, str(game_id), clean_title, target_price, current_price, str(steam_app_id) if steam_app_id else "")
    )

    if not is_premium:
        cursor.execute("UPDATE users SET total_added = total_added + 1 WHERE user_id = ?", (user_id,))

    conn.commit()
    conn.close()


# --- КОМАНДЫ И КНОПКИ МЕНЮ ---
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

    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, referred_by) VALUES (?, ?)",
        (user_id, referrer_id)
    )

    if is_new_user and referrer_id:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (referrer_id,))
        cursor.execute("UPDATE users SET bonus_slots = COALESCE(bonus_slots, 0) + 1 WHERE user_id = ?", (referrer_id,))
        try:
            await bot.send_message(
                referrer_id,
                "🎉 <b>По твоей ссылке пришёл новый друг!</b>\nТебе начислен <b>+1 бонусный слот</b> для отслеживания игр!",
                parse_mode="HTML"
            )
        except Exception:
            pass

    cursor.execute("SELECT only_steam FROM users WHERE user_id = ?", (user_id,))
    only_steam = cursor.fetchone()[0]
    conn.commit()
    conn.close()

    text = (
        "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
        "Я слежу за ценами в <b>Steam (регион СНГ, $)</b>, Epic Games Store, GOG и других магазинах.\n\n"
        "👇 <b>Выбери действие в меню ниже</b> или просто отправь:\n"
        "<code>/add Ведьмак 3 10</code>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())
    await message.answer("Настройка поиска по магазинам:", reply_markup=get_store_keyboard(only_steam))


# --- ПОШАГОВОЕ ДОБАВЛЕНИЕ ЧЕРЕЗ КНОПКУ ---
@dp.message(F.text == "➕ Добавить игру")
async def btn_add_start(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_title)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]
    ])
    await message.answer(
        "🎮 <b>Напиши название игры</b> (можно по-русски или сокращённо, например: <i>Ведьмак 3</i>, <i>Раст</i>, <i>Cyberpunk 2077</i>):",
        parse_mode="HTML",
        reply_markup=cancel_kb
    )


@dp.callback_query(F.data == "cancel_fsm")
async def cancel_fsm_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Добавление отменено.")
    await callback.answer()


@dp.message(AddGameStates.waiting_for_title)
async def fsm_receive_title(message: Message, state: FSMContext):
    if message.text.startswith("/") or message.text in ["📋 Мои игры", "🔥 Топ скидок", "🎁 Раздачи (0$)", "👥 Пригласить друга", "⚙️ Магазины"]:
        await state.clear()
        await message.answer("Добавление прервано. Выбери нужное действие в меню.", reply_markup=get_main_menu())
        return

    await state.update_data(game_title=message.text.strip())
    await state.set_state(AddGameStates.waiting_for_price)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_fsm")]
    ])
    await message.answer(
        f"💰 Отлично! Теперь введи <b>желаемую цену в долларах ($)</b> для игры <b>{message.text.strip()}</b> (например: <code>10</code> или <code>5.5</code>):",
        parse_mode="HTML",
        reply_markup=cancel_kb
    )


@dp.message(AddGameStates.waiting_for_price)
async def fsm_receive_price(message: Message, state: FSMContext):
    try:
        target_price = float(message.text.strip().replace(',', '.').replace('$', ''))
        if target_price < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректное число в долларах, например: <code>10</code> или <code>7.5</code>", parse_mode="HTML")
        return

    data = await state.get_data()
    game_title = data.get("game_title")
    await state.clear()
    await process_add_game(message, message.from_user.id, game_title, target_price)


# --- КОМАНДА /ADD ---
@dp.message(Command("add"))
async def add_game_cmd(message: Message, state: FSMContext):
    await state.clear()
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("Неверный формат. Пример: <code>/add Cyberpunk 2077 15</code>\nИли просто нажми кнопку <b>➕ Добавить игру</b> в меню.", parse_mode="HTML")
        return

    try:
        target_price = float(parts[-1].replace(',', '.').replace('$', ''))
        game_title = " ".join(parts[1:-1])
        await process_add_game(message, message.from_user.id, game_title, target_price)
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")


# --- МОИ ИГРЫ (/LIST) С КНОПКАМИ УДАЛЕНИЯ ---
async def send_games_list(user_id: int, message_obj: Message):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT rowid, game_name, target_price, current_price FROM tracked_games WHERE user_id = ?", (user_id,))
    games = cursor.fetchall()
    conn.close()

    if not games:
        await message_obj.answer("У тебя пока нет отслеживаемых игр. Нажми <b>➕ Добавить игру</b>!", parse_mode="HTML", reply_markup=get_main_menu())
        return

    text = "📋 <b>Твои отслеживаемые игры:</b>\n\n"
    buttons = []
    for rowid, name, target_p, curr_p in games:
        text += f"• <b>{name}</b>\n   Цель: <b>{target_p}$</b> | Сейчас: <b>{curr_p}$</b>\n\n"
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {name[:22]}", callback_data=f"del_{rowid}")])

    await message_obj.answer(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.message(Command("list"))
@dp.message(F.text == "📋 Мои игры")
async def list_games(message: Message):
    await send_games_list(message.from_user.id, message)


@dp.callback_query(F.data.startswith("del_"))
async def delete_game_callback(callback: CallbackQuery):
    rowid = int(callback.data.split("_")[1])
    user_id = callback.from_user.id

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (rowid, user_id))
    cursor.execute("SELECT rowid, game_name, target_price, current_price FROM tracked_games WHERE user_id = ?", (user_id,))
    games = cursor.fetchall()
    conn.commit()
    conn.close()

    await callback.answer("Игра удалена ✅")

    if not games:
        await callback.message.edit_text("Список отслеживаемых игр пуст.")
        return

    text = "📋 <b>Твои отслеживаемые игры:</b>\n\n"
    buttons = []
    for r_id, name, target_p, curr_p in games:
        text += f"• <b>{name}</b>\n   Цель: <b>{target_p}$</b> | Сейчас: <b>{curr_p}$</b>\n\n"
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {name[:22]}", callback_data=f"del_{r_id}")])

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.message(Command("remove"))
async def remove_game(message: Message):
    try:
        game_id = int(message.text.split()[1])
        conn = sqlite3.connect('games.db')
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (game_id, message.from_user.id))
        conn.commit()
        conn.close()
        await message.answer("Игра удалена из списка.")
    except (IndexError, ValueError):
        await message.answer("Используй кнопки в разделе <b>📋 Мои игры</b> или команду <code>/remove ID</code>", parse_mode="HTML")


# --- ТОП СКИДОК ДНЯ ---
@dp.message(Command("top"))
@dp.message(F.text == "🔥 Топ скидок")
async def top_deals_cmd(message: Message):
    await message.answer("🔥 Собираю самые жирные скидки на игры с высоким рейтингом...")
    deals = await fetch_top_deals()
    if not deals:
        await message.answer("Не удалось загрузить подборку. Попробуй через минуту.")
        return

    text = "🔥 <b>Топ скидок дня (рейтинг Steam 80%+):</b>\n\n"
    for d in deals:
        text += (
            f"🎮 <b>{d['title']}</b> (-{d['savings']}%)\n"
            f"   Цена: <b>{d['sale_price']}$</b> <s>{d['normal_price']}$</s> ({d['store']})\n"
            f"   👉 <a href='{d['url']}'>Открыть страницу сделки</a>\n\n"
        )
    text += "<i>Хочешь следить за конкретной игрой? Нажми ➕ Добавить игру!</i>"
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


# --- БЕСПЛАТНЫЕ РАЗДАЧИ (0$) ---
@dp.message(Command("free"))
@dp.message(F.text == "🎁 Раздачи (0$)")
async def free_games_cmd(message: Message):
    await message.answer("🔎 Проверяю актуальные бесплатные раздачи в магазинах...")
    freebies = await fetch_free_games()
    if not freebies:
        await message.answer("Сейчас нет активных раздач платных игр за 0$. Как только появится новая — я сразу пришлю уведомление!")
        return

    text = "🎁 <b>Актуальные бесплатные раздачи (0$):</b>\n\n"
    for item in freebies[:10]:
        text += (
            f"• <b>{item['title']}</b> (обычно {item['normal_price']}$)\n"
            f"  Магазин: <b>{item['store']}</b> — <a href='{item['url']}'>Забрать бесплатно</a>\n\n"
        )
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


# --- РЕФЕРАЛЬНАЯ СИСТЕМА ---
@dp.message(Command("ref"))
@dp.message(F.text == "👥 Пригласить друга")
async def referral_cmd(message: Message):
    user_id = message.from_user.id
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,))
    invited_count = cursor.fetchone()[0]
    cursor.execute("SELECT COALESCE(bonus_slots, 0) FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    bonus_slots = row[0] if row else 0
    conn.close()

    share_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📤 Отправить ссылку другу",
            switch_inline_query=f"\nЛови крутого бота, который отслеживает скидки в Steam и раздачи в Epic Games! 👇\n{ref_link}"
        )]
    ])

    text = (
        "👥 <b>Приглашай друзей — получай бонусные слоты!</b>\n\n"
        "За каждого друга, который запустит бота по твоей ссылке, ты получаешь <b>+1 слот</b> для отслеживания игр навсегда.\n\n"
        f"👤 Приглашено друзей: <b>{invited_count}</b>\n"
        f"🎁 Бонусных слотов: <b>+{bonus_slots}</b> (всего доступно: {3 + bonus_slots})\n\n"
        f"🔗 <b>Твоя ссылка:</b>\n<code>{ref_link}</code>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=share_kb)


# --- НАСТРОЙКА МАГАЗИНОВ ---
@dp.message(Command("store"))
@dp.message(F.text == "⚙️ Магазины")
async def store_cmd(message: Message):
    user_id = message.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam FROM users WHERE user_id = ?", (user_id,))
    only_steam = cursor.fetchone()[0]
    conn.commit()
    conn.close()

    mode_text = "только в <b>Steam (регион СНГ, $)</b>" if only_steam else "во <b>всех магазинах</b> (Steam СНГ, Epic, GOG и др.)"
    await message.answer(
        f"⚙️ Сейчас я ищу скидки {mode_text}.\nНажми кнопку ниже, чтобы переключить:",
        parse_mode="HTML",
        reply_markup=get_store_keyboard(only_steam)
    )


@dp.callback_query(F.data == "toggle_store")
async def toggle_store_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam FROM users WHERE user_id = ?", (user_id,))
    current_mode = cursor.fetchone()[0]

    new_mode = 0 if current_mode else 1
    cursor.execute("UPDATE users SET only_steam = ? WHERE user_id = ?", (new_mode, user_id))
    conn.commit()
    conn.close()

    status = "Теперь ищу ТОЛЬКО в Steam 🎮" if new_mode else "Теперь ищу ВО ВСЕХ магазинах 🌐"
    await callback.answer(status, show_alert=False)
    await callback.message.edit_reply_markup(reply_markup=get_store_keyboard(new_mode))


# --- МОНЕТИЗАЦИЯ (TELEGRAM STARS) ---
@dp.message(Command("buy"))
async def buy_premium(message: Message):
    prices = [LabeledPrice(label="Premium доступ", amount=100)]
    await bot.send_invoice(
        chat_id=message.chat.id,
        title="Премиум-доступ",
        description="Безлимитное добавление игр в отслеживание",
        payload="premium_100",
        provider_token="",
        currency="XTR",
        prices=prices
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
    await message.answer("🎉 <b>Оплата прошла успешно!</b>\nТеперь у тебя Премиум-доступ. Все лимиты сняты. Добавляй сколько хочешь!", parse_mode="HTML")


# --- ФОНОВАЯ ПРОВЕРКА ЦЕН И НОВЫХ РАЗДАЧ ---
async def check_prices():
    print("Проверяю цены и бесплатные раздачи...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    freebies = await fetch_free_games()
    if freebies:
        cursor.execute("SELECT user_id FROM users")
        all_users = [row[0] for row in cursor.fetchall()]

        for item in freebies:
            cursor.execute("SELECT deal_id FROM sent_freebies WHERE deal_id = ?", (item["deal_id"],))
            if not cursor.fetchone():
                cursor.execute("INSERT INTO sent_freebies (deal_id) VALUES (?)", (item["deal_id"],))
                msg_text = (
                    f"🎁 <b>ХАЛЯВА! Новая бесплатная раздача!</b>\n\n"
                    f"Игра: <b>{item['title']}</b> (обычно {item['normal_price']}$)\n"
                    f"Магазин: <b>{item['store']}</b>\n"
                    f"👉 <a href='{item['url']}'>Забрать за 0$</a>"
                )
                for uid in all_users:
                    try:
                        await bot.send_message(uid, msg_text, parse_mode="HTML", disable_web_page_preview=True)
                    except Exception:
                        pass

    cursor.execute('''SELECT t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, t.steam_app_id, COALESCE(u.only_steam, 0)
                      FROM tracked_games t
                      LEFT JOIN users u ON t.user_id = u.user_id''')
    games = cursor.fetchall()

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for user_id, game_id, game_name, target_price, last_price, steam_app_id, only_steam in games:
            try:
                candidates = []

                if str(game_id).startswith("steam_"):
                    steam_cis_price = await get_steam_cis_price(session, steam_app_id)
                    if steam_cis_price is not None:
                        steam_link = f"https://store.steampowered.com/app/{steam_app_id}/"
                        candidates.append((steam_cis_price, "Steam", steam_link))
                else:
                    url = "https://www.cheapshark.com/api/1.0/games"
                    params = {"id": game_id}
                    async with session.get(url, params=params, timeout=8) as response:
                        if response.status == 200:
                            data = await response.json()
                            deals = data.get("deals", [])
                            if not steam_app_id:
                                steam_app_id = data.get("info", {}).get("steamAppID")

                            steam_cis_price = await get_steam_cis_price(session, steam_app_id)

                            if steam_cis_price is not None:
                                steam_link = f"https://store.steampowered.com/app/{steam_app_id}/"
                                candidates.append((steam_cis_price, "Steam", steam_link))

                            if not only_steam:
                                for d in deals:
                                    store_id = str(d.get("storeID", ""))
                                    if store_id == "1" and steam_cis_price is not None:
                                        continue
                                    price = float(d.get("price", 999))
                                    store_name = STORES.get(store_id, "онлайн-магазине")
                                    link = f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"
                                    candidates.append((price, store_name, link))
                            elif steam_cis_price is None:
                                for d in deals:
                                    if str(d.get("storeID")) == "1":
                                        link = f"https://www.cheapshark.com/redirect?dealID={d.get('dealID')}"
                                        candidates.append((float(d.get("price", 999)), "Steam", link))

                if candidates:
                    new_price, store_name, buy_link = min(candidates, key=lambda x: x[0])
                    cursor.execute(
                        "UPDATE tracked_games SET current_price = ? WHERE user_id = ? AND game_id = ?",
                        (new_price, user_id, game_id)
                    )

                    if new_price <= target_price and new_price < last_price:
                        share_kb = InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(
                                text="📢 Позвать друга в кооп",
                                switch_inline_query=f"\nСмотри, на {game_name} сейчас скидка — стоит всего {new_price}$ в {store_name}!"
                            )]
                        ])
                        await bot.send_message(
                            user_id,
                            f"🔥 <b>СКИДКА!</b>\n"
                            f"Игра: <b>{game_name}</b>\n"
                            f"Магазин: <b>{store_name}</b>\n"
                            f"Цена упала до: <b>{new_price}$</b> (твоя цель: {target_price}$)\n"
                            f"👉 <a href='{buy_link}'>Забрать по скидке</a>",
                            parse_mode="HTML",
                            reply_markup=share_kb
                        )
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
