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
class AddGameStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_price = State()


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
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0,
                       only_steam INTEGER DEFAULT 0, bonus_slots INTEGER DEFAULT 0, referred_by INTEGER DEFAULT NULL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sent_freebies
                      (deal_id TEXT PRIMARY KEY)''')

    for col in [
        "ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN bonus_slots INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referred_by INTEGER DEFAULT NULL"
    ]:
        try:
            cursor.execute(col)
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()


def normalize_game_title(raw_title: str) -> str:
    cleaned = re.sub(r'["\'«»“”]', '', raw_title).strip()
    return ALIASES.get(cleaned.lower(), cleaned)


async def get_steam_cis_price(session: aiohttp.ClientSession, steam_app_id: str):
    if not steam_app_id:
        return None
    url = "https://steampowered.com"
    params = {"appids": str(steam_app_id), "cc": "by", "l": "russian"}
    try:
        async with session.get(url, params=params, timeout=5) as resp:
            if resp.status == 200:
                data = await resp.json()
                app_data = data.get(str(steam_app_id), {})
                if app_data.get("success"):
                    game_info = app_data.get("data", {})
                    if game_info.get("is_free"):
                        return 0.0
                    price_overview = game_info.get("price_overview")
                    if price_overview:
                        return round(price_overview.get("final", 0) / 100.0, 2)
    except Exception as e:
        print(f"Ошибка Steam API ({steam_app_id}): {e}")
    return None
async def search_game(title: str, only_steam: bool = False):
    search_title = normalize_game_title(title)
    url = "https://cheapshark.com"
    params = {"title": search_title, "limit": 25}

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    return None, None, None, None, None

                data = await response.json()
                if not data:
                    return None, None, None, None, None

                best_matches = []
                search_words = set(re.findall(r'\w+', search_title.lower()))

                for game in data:
                    external_title = game.get('external', '')
                    game_words = set(re.findall(r'\w+', external_title.lower()))
                    ratio = difflib.SequenceMatcher(None, search_title.lower(), external_title.lower()).ratio()
                    words_match = search_words.issubset(game_words) and len(search_words) > 0
                    if ratio > 0.85 or words_match:
                        best_matches.append(game)

                if not best_matches:
                    return None, None, None, None, None

                best_matches.sort(key=lambda x: -difflib.SequenceMatcher(None, search_title.lower(), x.get('external', '').lower()).ratio())
                target = best_matches[0]
                game_id = target.get('gameID')
                clean_title = target.get('external', search_title)
                steam_app_id = target.get('steamAppID')

                async with session.get("https://cheapshark.com", params={"id": game_id}) as det_resp:
                    if det_resp.status == 200:
                        det_data = await det_resp.json()
                        deals = det_data.get("deals", [])
                        cheapest_ever = float(det_data.get("cheapestPriceEver", {}).get("price", 0))

                        cis_steam_price = await get_steam_cis_price(session, steam_app_id)
                        candidates = []

                        if cis_steam_price is not None:
                            candidates.append((cis_steam_price, "Steam"))

                        if not only_steam:
                            for d in deals:
                                s_id = str(d.get("storeID", ""))
                                if s_id == "1" and cis_steam_price is not None:
                                    continue
                                price = float(d.get("price", 999))
                                s_name = STORES.get(s_id, f"Магазин #{s_id}")
                                candidates.append((price, s_name))
                        elif cis_steam_price is None:
                            for d in deals:
                                if str(d.get("storeID")) == "1":
                                    candidates.append((float(d.get("price", 999)), "Steam"))

                        if candidates:
                            candidates.sort(key=lambda x: x[0])
                            best_price, best_store = candidates[0]
                            return game_id, best_price, clean_title, best_store, cheapest_ever

                return None, None, None, None, None
        except Exception as e:
            print(f"Ошибка запроса к API: {e}")
            return None, None, None, None, None


def get_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить игру"), KeyboardButton(text="📋 Мои игры")],
            [KeyboardButton(text="🎁 Раздачи (0$)"), KeyboardButton(text="🔥 Топ скидок")],
            [KeyboardButton(text="⚙️ Магазины"), KeyboardButton(text="👥 Пригласить друга")]
        ],
        resize_keyboard=True
    )


def get_store_keyboard(only_steam: int) -> InlineKeyboardMarkup:
    btn_text = "🎮 Режим: Только Steam (нажми, чтобы сменить)" if only_steam else "🌐 Режим: Все магазины (нажми, чтобы сменить)"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=btn_text, callback_data="toggle_store")]
    ])


async def process_and_save_game(message: Message, user_id: int, game_title: str, target_price: float):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT is_premium, total_added, only_steam, COALESCE(bonus_slots, 0) FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    is_premium, total_added, only_steam, bonus_slots = user[0], user[1], bool(user[2]), user[3]

    await message.answer(f"🔎 Ищу игру '<b>{game_title}</b>'...", parse_mode="HTML")
    game_id, current_price, clean_title, store_name, cheapest_ever = await search_game(game_title, only_steam=only_steam)

    if not game_id or current_price is None:
        conn.close()
        hint = " (включен фильтр <b>Только Steam</b>, смени через ⚙️ Магазины)" if only_steam else ""
        await message.answer(f"Игра не найдена{hint}. Попробуй написать название на английском.", parse_mode="HTML", reply_markup=get_main_menu())
        return

    cursor.execute("SELECT rowid FROM tracked_games WHERE user_id = ? AND game_id = ?", (user_id, str(game_id)))
    existing = cursor.fetchone()

    if existing:
        cursor.execute(
            "UPDATE tracked_games SET target_price = ?, current_price = ? WHERE rowid = ?",
            (target_price, current_price, existing[0])
        )
        conn.commit()
        conn.close()
        await message.answer(
            f"🔄 Игра <b>{clean_title}</b> уже была в твоём списке!\n"
            f"Обновил целевую цену на <b>{target_price}$</b> (сейчас: {current_price}$ в {store_name}).",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )
        return

    max_active_slots = 3 + bonus_slots
    if not is_premium:
        cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
        count = cursor.fetchone()[0]
        if count >= max_active_slots:
            conn.close()
            await message.answer(
                f"🚫 <b>Достигнут лимит активных игр ({max_active_slots} шт.).</b>\n\n"
                "Удали игру в «📋 Мои игры», пригласи друга (+1 слот) или купи Премиум (безлимит): /buy",
                parse_mode="HTML",
                reply_markup=get_main_menu()
            )
            return

    history_note = ""
    if cheapest_ever and cheapest_ever > 0:
        history_note = f"\n📉 Исторический минимум: <b>{cheapest_ever}$</b>"
        if target_price < cheapest_ever:
            history_note += " <i>(твоя цель ниже рекорда — придётся подождать!)</i>"

    if current_price <= target_price:
        await message.answer(
            f"🔥 <b>Ого!</b> Игра <b>{clean_title}</b> уже стоит <b>{current_price}$</b> в <b>{store_name}</b> — это дешевле твоей цели ({target_price}$)!"
            f"{history_note}\n\nСоветую брать прямо сейчас!",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )
    else:
        await message.answer(
            f"✅ Добавлено!\n"
            f"Игра: <b>{clean_title}</b>\n"
            f"Лучшая цена сейчас: <b>{current_price}$</b> ({store_name})"
            f"{history_note}\n\n"
            f"Я сообщу, когда цена упадет до <b>{target_price}$</b>.",
            parse_mode="HTML",
            reply_markup=get_main_menu()
        )

    cursor.execute(
        "INSERT INTO tracked_games VALUES (?, ?, ?, ?, ?)",
        (user_id, str(game_id), clean_title, target_price, current_price)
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
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))

    ref_bonus_text = ""
    if is_new_user and command.args and command.args.startswith("ref_"):
        try:
            referrer_id = int(command.args.split("_")[1])
            if referrer_id != user_id:
                cursor.execute("UPDATE users SET referred_by = ? WHERE user_id = ?", (referrer_id, user_id))
                cursor.execute("UPDATE users SET bonus_slots = COALESCE(bonus_slots, 0) + 1 WHERE user_id = ?", (referrer_id,))
                ref_bonus_text = "\n🎁 Ты перешёл по приглашению друга!"
                try:
                    await bot.send_message(
                        referrer_id,
                        "🎉 <b>По твоей ссылке пришёл друг!</b>\nТебе начислен <b>+1 бесплатный слот</b> для отслеживания игр!",
                        parse_mode="HTML"
                    )
                except Exception:
                    pass
        except ValueError:
            pass

    cursor.execute("SELECT only_steam, COALESCE(bonus_slots, 0) FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    only_steam, bonus_slots = row[0], row[1]
    conn.commit()
    conn.close()

    text = (
        f"Привет! Я — <b>Лови Скидку</b> 🎮{ref_bonus_text}\n\n"
        "Я слежу за ценами в Steam, Epic Games, GOG и присылаю уведомление, когда игра дешевеет или раздаётся бесплатно.\n\n"
        "Пользуйся кнопками меню внизу 👇 или командой:\n"
        "<code>/add Ведьмак 3 10</code>\n\n"
        f"⭐ Доступно слотов: <b>{3 + bonus_slots}</b> (безлимит: <code>/buy</code>)"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=get_main_menu())
    await message.answer("Выбор магазинов для поиска:", reply_markup=get_store_keyboard(only_steam))


@dp.message(F.text == "➕ Добавить игру")
async def btn_add_game(message: Message, state: FSMContext):
    await state.set_state(AddGameStates.waiting_for_title)
    await message.answer("🎮 Напиши <b>название игры</b> (можно по-русски, например: <i>Раст</i>, <i>Ведьмак 3</i>, <i>GTA 5</i>):", parse_mode="HTML")


@dp.message(AddGameStates.waiting_for_title)
async def process_game_title_step(message: Message, state: FSMContext):
    if message.text.startswith("/") or message.text in ["📋 Мои игры", "🎁 Раздачи (0$)", "🔥 Топ скидок", "⚙️ Магазины", "👥 Пригласить друга"]:
        await state.clear()
        await message.answer("Добавление отменено. Выбери нужное действие в меню:", reply_markup=get_main_menu())
        return

    await state.update_data(game_title=message.text.strip())
    await state.set_state(AddGameStates.waiting_for_price)
    await message.answer("💵 До какой цены в <b>долларах ($)</b> ждать скидку?\n<i>Напиши просто число, например: 10</i>", parse_mode="HTML")


@dp.message(AddGameStates.waiting_for_price)
async def process_game_price_step(message: Message, state: FSMContext):
    try:
        target_price = float(message.text.strip().replace(',', '.'))
        data = await state.get_data()
        game_title = data.get("game_title")
        await state.clear()
        await process_and_save_game(message, message.from_user.id, game_title, target_price)
    except ValueError:
        await message.answer("❌ Введи цену числом (например: <code>10</code> или <code>7.5</code>):", parse_mode="HTML")


@dp.message(Command("add"))
async def add_game_cmd(message: Message, state: FSMContext):
    await state.clear()
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("Пример: <code>/add Cyberpunk 2077 15</code>\nИли просто нажми кнопку <b>«➕ Добавить игру»</b>.", parse_mode="HTML")
        return
    try:
        target_price = float(parts[-1].replace(',', '.'))
        game_title = " ".join(parts[1:-1])
        await process_and_save_game(message, message.from_user.id, game_title, target_price)
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")


@dp.message(F.text == "📋 Мои игры")
@dp.message(Command("list"))
async def list_games(message: Message):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT rowid, game_name, target_price, current_price FROM tracked_games WHERE user_id = ?", (message.from_user.id,))
    games = cursor.fetchall()
    conn.close()

    if not games:
        await message.answer("У тебя пока нет отслеживаемых игр. Нажми <b>«➕ Добавить игру»</b>!", parse_mode="HTML")
        return

    text = "<b>📋 Твои отслеживаемые игры:</b>\n\n"
    buttons = []
    for row_id, name, target, current in games:
        text += f"• <b>{name}</b>\n  Цель: <b>{target}$</b> | Сейчас: <b>{current}$</b>\n\n"
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {name[:25]}", callback_data=f"del_{row_id}")])

    await message.answer(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.callback_query(F.data.startswith("del_"))
async def delete_game_callback(callback: CallbackQuery):
    row_id = int(callback.data.split("_")[1])
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (row_id, callback.from_user.id))
    conn.commit()
    conn.close()

    await callback.answer("Игра удалена!")
    await callback.message.delete()
    await list_games(callback.message)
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
        await message.answer("Используй кнопку <b>«📋 Мои игры»</b> для удаления одним нажатием.", parse_mode="HTML")


@dp.message(F.text == "⚙️ Магазины")
@dp.message(Command("store"))
async def store_cmd(message: Message):
    user_id = message.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam FROM users WHERE user_id = ?", (user_id,))
    only_steam = cursor.fetchone()[0]
    conn.commit()
    conn.close()

    mode_text = "только в <b>Steam</b>" if only_steam else "во <b>всех магазинах</b> (Steam, Epic, GOG и др.)"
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


@dp.message(F.text == "🎁 Раздачи (0$)")
@dp.message(Command("free"))
async def free_games_cmd(message: Message):
    await message.answer("🔎 Проверяю бесплатные раздачи в магазинах...")
    url = "https://cheapshark.com"
    params = {"upperPrice": 0, "pageSize": 20}

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    freebies = [d for d in data if float(d.get("normalPrice", 0)) > 0]
                    if not freebies:
                        await message.answer("Сейчас платных игр на 100% бесплатной раздаче не найдено. Как только появится — я пришлю уведомление!")
                        return

                    text = "🎁 <b>Актуальные бесплатные раздачи (0$):</b>\n\n"
                    for item in freebies[:10]:
                        title = item.get("title", "Игра")
                        normal = item.get("normalPrice", "0")
                        store = STORES.get(str(item.get("storeID", "")), "Магазин")
                        deal_id = item.get("dealID")
                        text += f"• <b>{title}</b> (обычно {normal}$)\n  Магазин: {store} — <a href='https://cheapshark.com{deal_id}'>Забрать</a>\n\n"

                    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)
        except Exception as e:
            print(f"Ошибка /free: {e}")
            await message.answer("Не удалось загрузить раздачи. Попробуй чуть позже.")


@dp.message(F.text == "🔥 Топ скидок")
@dp.message(Command("top"))
async def top_deals_cmd(message: Message):
    await message.answer("🔎 Подбираю лучшие скидки с высоким рейтингом...")
    url = "https://cheapshark.com"
    params = {"storeID": "1", "upperPrice": 15, "steamRating": 80, "sortBy": "Savings", "pageSize": 10}

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if not data:
                        await message.answer("Не удалось получить подборку скидок.")
                        return

                    text = "🔥 <b>Топ скидок дня (рейтинг Steam 80%+):</b>\n\n"
                    for item in data[:8]:
                        title = item.get("title")
                        sale = item.get("salePrice")
                        normal = item.get("normalPrice")
                        savings = round(float(item.get("savings", 0)))
                        app_id = item.get("steamAppID")
                        link = f"https://steampowered.com{app_id}/" if app_id else f"https://cheapshark.com{item.get('dealID')}"
                        text += f"• <b>{title}</b> — <b>-{savings}%</b>\n  Цена: <b>{sale}$</b> (вместо {normal}$) 👉 <a href='{link}'>Steam</a>\n\n"

                    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)
        except Exception as e:
            print(f"Ошибка /top: {e}")
            await message.answer("Ошибка при загрузке скидок.")


@dp.message(F.text == "👥 Пригласить друга")
@dp.message(Command("ref"))
async def referral_cmd(message: Message):
    user_id = message.from_user.id
    bot_info = await bot.get_me()
    ref_link = f"https://t.me{bot_info.username}?start=ref_{user_id}"

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COALESCE(bonus_slots, 0) FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    bonus = row[0] if row else 0
    conn.close()

    share_text = f"Лови крутого бота, который отслеживает скидки на игры в Steam и Epic Games и присылает бесплатные раздачи: {ref_link}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Отправить ссылку другу", switch_inline_query=share_text)]
    ])

    await message.answer(
        f"👥 <b>Зови друзей и получай бесплатные слоты!</b>\n\n"
        f"За каждого друга, который запустит бота по твоей ссылке, ты получишь <b>+1 слот</b> для отслеживания игр навсегда.\n\n"
        f"🎁 Твои бонусные слоты: <b>+{bonus}</b>\n"
        f"🔗 Твоя ссылка:\n<code>{ref_link}</code>",
        parse_mode="HTML",
        reply_markup=kb
    )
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
    await message.answer("🎉 <b>Оплата прошла успешно!</b>\nТеперь у тебя Премиум-доступ. Все лимиты сняты!", parse_mode="HTML")


async def check_freebies(session: aiohttp.ClientSession, cursor):
    try:
        async with session.get("https://cheapshark.com", params={"upperPrice": 0, "pageSize": 15}) as resp:
            if resp.status == 200:
                data = await resp.json()
                freebies = [d for d in data if float(d.get("normalPrice", 0)) >= 4.99]
                if not freebies:
                    return

                cursor.execute("SELECT user_id FROM users")
                users = [r[0] for r in cursor.fetchall()]

                for item in freebies:
                    deal_id = item.get("dealID")
                    cursor.execute("SELECT deal_id FROM sent_freebies WHERE deal_id = ?", (deal_id,))
                    if cursor.fetchone():
                        continue

                    cursor.execute("INSERT INTO sent_freebies (deal_id) VALUES (?)", (deal_id,))
                    title = item.get("title", "Игра")
                    normal = item.get("normalPrice")
                    store = STORES.get(str(item.get("storeID", "")), "магазине")

                    msg_text = (
                        f"🎁 <b>ХАЛЯВА! Новая бесплатная раздача!</b>\n\n"
                        f"Игра: <b>{title}</b> (обычно {normal}$)\n"
                        f"Магазин: <b>{store}</b>\n"
                        f"👉 <a href='https://cheapshark.com{deal_id}'>Забрать за 0$</a>"
                    )
                    for uid in users:
                        try:
                            await bot.send_message(uid, msg_text, parse_mode="HTML", disable_web_page_preview=True)
                            await asyncio.sleep(0.05)
                        except Exception:
                            pass
    except Exception as e:
        print(f"Ошибка проверки раздач: {e}")


async def check_prices():
    print("Проверяю цены и раздачи...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''SELECT t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, COALESCE(u.only_steam, 0)
                      FROM tracked_games t
                      LEFT JOIN users u ON t.user_id = u.user_id''')
    games = cursor.fetchall()

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        await check_freebies(session, cursor)

        for user_id, game_id, game_name, target_price, last_price, only_steam in games:
            try:
                url = "https://cheapshark.com"
                async with session.get(url, params={"id": game_id}) as response:
                    if response.status == 200:
                        data = await response.json()
                        deals = data.get("deals", [])
                        steam_app_id = data.get("info", {}).get("steamAppID")

                        cis_steam_price = await get_steam_cis_price(session, steam_app_id)
                        candidates = []

                        if cis_steam_price is not None:
                            steam_link = f"https://steampowered.com{steam_app_id}/"
                            candidates.append((cis_steam_price, "Steam", steam_link))

                        if not only_steam:
                            for d in deals:
                                s_id = str(d.get("storeID", ""))
                                if s_id == "1" and cis_steam_price is not None:
                                    continue
                                price = float(d.get("price", 999))
                                s_name = STORES.get(s_id, "онлайн-магазине")
                                link = f"https://cheapshark.com{d.get('dealID')}"
                                candidates.append((price, s_name, link))
                        elif cis_steam_price is None:
                            for d in deals:
                                if str(d.get("storeID")) == "1":
                                    link = f"https://cheapshark.com{d.get('dealID')}"
                                    candidates.append((float(d.get("price", 999)), "Steam", link))

                        if candidates:
                            candidates.sort(key=lambda x: x[0])
                            new_price, store_name, deal_link = candidates[0]

                            cursor.execute(
                                "UPDATE tracked_games SET current_price = ? WHERE user_id = ? AND game_id = ?",
                                (new_price, user_id, game_id)
                            )

                            if new_price <= target_price and new_price < last_price:
                                await bot.send_message(
                                    user_id,
                                    f"🔥 <b>СКИДКА!</b>\n"
                                    f"Игра: <b>{game_name}</b>\n"
                                    f"Магазин: <b>{store_name}</b>\n"
                                    f"Цена упала до: <b>{new_price}$</b> (твоя цель: {target_price}$)\n"
                                    f"👉 <a href='{deal_link}'>Забрать по скидке</a>",
                                    parse_mode="HTML"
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
