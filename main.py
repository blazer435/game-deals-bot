import asyncio
import sqlite3
import os
import re
import aiohttp
import difflib
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    LabeledPrice,
    PreCheckoutQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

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
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL, steam_app_id TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0, only_steam INTEGER DEFAULT 0)''')

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN only_steam INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE tracked_games ADD COLUMN steam_app_id TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


def normalize_game_title(raw_title: str) -> str:
    cleaned = re.sub(r'["\'«»“”]', '', raw_title).strip()
    lower_key = cleaned.lower()
    return ALIASES.get(lower_key, cleaned)


# Получаем точную региональную цену Steam (СНГ / Беларусь, в долларах USD)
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
                if app_data.get("success"):
                    game_info = app_data.get("data", {})
                    if game_info.get("is_free"):
                        return 0.0
                    price_overview = game_info.get("price_overview")
                    if price_overview and "final" in price_overview:
                        return round(price_overview["final"] / 100.0, 2)
    except Exception as e:
        print(f"Ошибка Steam API для {steam_app_id}: {e}")
    return None


async def search_game(title: str, only_steam: bool = False):
    search_title = normalize_game_title(title)
    url = "https://www.cheapshark.com/api/1.0/games"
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

                # Запрашиваем региональную цену Steam (СНГ в USD)
                steam_cis_price = await get_steam_cis_price(session, steam_app_id)

                details_url = "https://www.cheapshark.com/api/1.0/games"
                async with session.get(details_url, params={"id": game_id}) as det_resp:
                    if det_resp.status == 200:
                        det_data = await det_resp.json()
                        deals = det_data.get("deals", [])

                        candidates = []

                        # Добавляем актуальную региональную цену Steam, если она есть
                        if steam_cis_price is not None:
                            candidates.append((steam_cis_price, "Steam"))

                        # Если не включен режим "Только Steam", добавляем остальные магазины
                        if not only_steam:
                            for d in deals:
                                st_id = str(d.get("storeID", ""))
                                if st_id == "1":
                                    if steam_cis_price is None:
                                        candidates.append((float(d.get("price", 999)), "Steam"))
                                else:
                                    st_name = STORES.get(st_id, f"Магазин #{st_id}")
                                    candidates.append((float(d.get("price", 999)), st_name))
                        elif steam_cis_price is None:
                            for d in deals:
                                if str(d.get("storeID", "")) == "1":
                                    candidates.append((float(d.get("price", 999)), "Steam"))

                        if candidates:
                            candidates.sort(key=lambda x: x[0])
                            best_price, best_store = candidates[0]
                            return game_id, best_price, clean_title, best_store, steam_app_id

                return None, None, None, None, None
        except Exception as e:
            print(f"Ошибка запроса к API: {e}")
            return None, None, None, None, None


def get_store_keyboard(only_steam: int) -> InlineKeyboardMarkup:
    btn_text = "🎮 Режим: Только Steam (нажми, чтобы сменить)" if only_steam else "🌐 Режим: Все магазины (нажми, чтобы сменить)"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=btn_text, callback_data="toggle_store")]
    ])


@dp.message(Command("start"))
async def start_cmd(message: Message):
    user_id = message.from_user.id
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT only_steam FROM users WHERE user_id = ?", (user_id,))
    only_steam = cursor.fetchone()[0]
    conn.commit()
    conn.close()

    text = (
        "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
        "Я помогаю не переплачивать за игры. Вот что я умею:\n"
        "🔎 Добавлять игры в отслеживание (с учётом региональных цен Steam СНГ).\n"
        "🔔 Присылать уведомление, когда цена падает до нужной.\n\n"
        "<b>Как пользоваться:</b>\n"
        "Отправь команду: <code>/add Название_игры Твоя_цена</code>\n"
        "<i>Пример: /add Ведьмак 3 10</i> (я напишу, если цена упадет до 10$)\n\n"
        "Посмотреть список твоих игр: <code>/list</code>\n"
        "Удалить игру: <code>/remove ID_игры</code>\n"
        "Выбрать магазины: <code>/store</code>\n\n"
        "⭐ <b>В бесплатной версии можно добавить до 3 игр.</b>\n"
        "Купить Премиум (безлимит) можно командой <code>/buy</code>."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=get_store_keyboard(only_steam))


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


@dp.message(Command("add"))
async def add_game(message: Message):
    user_id = message.from_user.id

    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()

    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cursor.execute("SELECT is_premium, total_added, only_steam FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    is_premium = user[0]
    total_added = user[1]
    only_steam = bool(user[2])

    try:
        parts = message.text.split()
        if len(parts) < 3:
            await message.answer("Неверный формат. Пример: <code>/add Cyberpunk 2077 15</code>", parse_mode="HTML")
            return

        target_price = float(parts[-1].replace(',', '.'))
        game_title = " ".join(parts[1:-1])

        await message.answer(f"🔎 Ищу игру '<b>{game_title}</b>'...", parse_mode="HTML")
        game_id, current_price, clean_title, store_name, steam_app_id = await search_game(game_title, only_steam=only_steam)

        if not game_id or current_price is None:
            hint = " (включен фильтр <b>Только Steam</b>, попробуй переключить через /store)" if only_steam else ""
            await message.answer(f"Игра не найдена{hint}. Попробуй написать название на английском.", parse_mode="HTML")
            return

        cursor.execute("SELECT rowid FROM tracked_games WHERE user_id = ? AND game_id = ?", (user_id, str(game_id)))
        existing = cursor.fetchone()

        if existing:
            cursor.execute(
                "UPDATE tracked_games SET target_price = ?, current_price = ?, steam_app_id = ? WHERE rowid = ?",
                (target_price, current_price, str(steam_app_id or ""), existing[0])
            )
            conn.commit()
            await message.answer(
                f"🔄 Игра <b>{clean_title}</b> уже была в твоём списке!\n"
                f"Обновил целевую цену на <b>{target_price}$</b> (сейчас: {current_price}$ в {store_name}).",
                parse_mode="HTML"
            )
            return

        if not is_premium:
            cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
            count = cursor.fetchone()[0]
            if count >= 3:
                await message.answer(
                    "🚫 <b>У тебя уже 3 активные игры (максимум для бесплатной версии).</b>\n\n"
                    "Удали старую игру через /list и /remove, чтобы добавить новую, либо купи Премиум за 100 Stars: /buy",
                    parse_mode="HTML"
                )
                return

            if total_added >= 10:
                await message.answer(
                    "🚫 <b>Ты исчерпал лимит бесплатных добавлений (10 игр).</b>\n\n"
                    "Чтобы добавлять игры без ограничений, купи Премиум за 100 Stars: /buy",
                    parse_mode="HTML"
                )
                return

        if current_price <= target_price:
            await message.answer(
                f"🔥 <b>Ого!</b> Игра <b>{clean_title}</b> уже стоит <b>{current_price}$</b> в <b>{store_name}</b> — это дешевле твоей цели ({target_price}$)!\n"
                "Советую брать прямо сейчас!",
                parse_mode="HTML"
            )
        else:
            await message.answer(
                f"✅ Добавлено!\n"
                f"Игра: <b>{clean_title}</b>\n"
                f"Лучшая цена сейчас: <b>{current_price}$</b> ({store_name})\n"
                f"Я сообщу, когда цена упадет до {target_price}$",
                parse_mode="HTML"
            )

        cursor.execute(
            "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, str(game_id), clean_title, target_price, current_price, str(steam_app_id or ""))
        )

        if not is_premium:
            cursor.execute("UPDATE users SET total_added = total_added + 1 WHERE user_id = ?", (user_id,))

        conn.commit()
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")
    finally:
        conn.close()


@dp.message(Command("list"))
async def list_games(message: Message):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT rowid, game_name, target_price, current_price FROM tracked_games WHERE user_id = ?", (message.from_user.id,))
    games = cursor.fetchall()
    conn.close()

    if not games:
        await message.answer("У тебя пока нет отслеживаемых игр. Добавь первую через <code>/add</code>", parse_mode="HTML")
        return

    text = "<b>Твои игры:</b>\n\n"
    for game in games:
        text += f"ID: <code>{game[0]}</code> | <b>{game[1]}</b>\nЦель: {game[2]}$ | Сейчас: {game[3]}$\n\n"
    await message.answer(text, parse_mode="HTML")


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
        await message.answer("Ошибка. Используй: <code>/remove ID_игры</code>", parse_mode="HTML")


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


async def check_prices():
    print("Проверяю цены...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''SELECT t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, COALESCE(u.only_steam, 0), t.steam_app_id
                      FROM tracked_games t
                      LEFT JOIN users u ON t.user_id = u.user_id''')
    games = cursor.fetchall()

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for user_id, game_id, game_name, target_price, last_price, only_steam, steam_app_id in games:
            try:
                steam_cis_price = await get_steam_cis_price(session, steam_app_id)
                url = "https://www.cheapshark.com/api/1.0/games"
                params = {"id": game_id}

                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        deals = data.get("deals", [])
                        candidates = []

                        if steam_cis_price is not None:
                            steam_link = f"https://store.steampowered.com/app/{steam_app_id}"
                            candidates.append((steam_cis_price, "Steam", steam_link))

                        if not only_steam:
                            for d in deals:
                                st_id = str(d.get("storeID", ""))
                                if st_id == "1":
                                    if steam_cis_price is None:
                                        link = f"https://www.cheapshark.com/redirect?dealID={d['dealID']}"
                                        candidates.append((float(d.get("price", 999)), "Steam", link))
                                else:
                                    st_name = STORES.get(st_id, "онлайн-магазине")
                                    link = f"https://www.cheapshark.com/redirect?dealID={d['dealID']}"
                                    candidates.append((float(d.get("price", 999)), st_name, link))
                        elif steam_cis_price is None:
                            for d in deals:
                                if str(d.get("storeID", "")) == "1":
                                    link = f"https://www.cheapshark.com/redirect?dealID={d['dealID']}"
                                    candidates.append((float(d.get("price", 999)), "Steam", link))

                        if candidates:
                            candidates.sort(key=lambda x: x[0])
                            new_price, store_name, buy_link = candidates[0]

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
                                    f"👉 <a href='{buy_link}'>Забрать по скидке</a>",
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
