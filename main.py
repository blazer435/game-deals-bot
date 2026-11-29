import asyncio
import sqlite3
import os
import aiohttp
import difflib
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

HEADERS = {
    "User-Agent": "LoviSkidkuBot/1.0 (Telegram Bot)"
}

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
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL)''')
    # Обновленная таблица пользователей
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, is_premium INTEGER DEFAULT 0, total_added INTEGER DEFAULT 0)''')
    conn.commit()
    conn.close()

# --- ПОИСК ИГРЫ ---
async def search_game(title: str):
    url = "https://www.cheapshark.com/api/1.0/deals"
    params = {"title": title, "pageSize": 20}
    
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if not data:
                        return None, None, None
                    
                    best_matches = []
                    
                    for deal in data:
                        deal_title = deal.get('title', '')
                        
                        # 1. Проверяем схожесть через difflib (должно совпадать минимум на 85%)
                        ratio = difflib.SequenceMatcher(None, title.lower(), deal_title.lower()).ratio()
                        
                        # 2. Или проверяем, что все слова из запроса есть в названии игры
                        words_match = all(word in deal_title.lower() for word in title.lower().split())
                        
                        if ratio > 0.85 or words_match:
                            best_matches.append(deal)
                    
                    if best_matches:
                        # Если нашли точные совпадения, выбираем самое дешевое
                        best_matches.sort(key=lambda x: float(x.get('salePrice', 999)))
                        target = best_matches[0]
                        
                        game_id = target.get('gameID') or target.get('steamAppID') or target.get('title')
                        current_price = float(target.get('salePrice', 0))
                        clean_title = target.get('title', title)
                        return game_id, current_price, clean_title
                        
                return None, None, None
        except Exception as e:
            print(f"Ошибка запроса к API: {e}")
            return None, None, None
            
# --- КОМАНДЫ БОТА ---
@dp.message(Command("start"))
async def start_cmd(message: Message):
    text = (
        "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
        "Я помогаю не переплачивать за игры. Вот что я умею:\n"
        "🔎 Добавлять игры в отслеживание.\n"
        "🔔 Присылать уведомление, когда цена падает до нужной.\n\n"
        "<b>Как пользоваться:</b>\n"
        "Отправь команду: <code>/add Название_игры Твоя_цена</code>\n"
        "<i>Пример: /add Cyberpunk 2077 15</i> (я напишу, если цена упадет до 15$)\n\n"
        "Посмотреть список твоих игр: <code>/list</code>\n"
        "Удалить игру: <code>/remove ID_игры</code>\n\n"
        "⭐ <b>В бесплатной версии можно добавить до 3 игр.</b>\n"
        "Купить Премиум (безлимит) можно командой <code>/buy</code>."
    )
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("add"))
async def add_game(message: Message):
    user_id = message.from_user.id
    
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    
    # Проверяем, есть ли пользователь в базе. Если нет - создаем.
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    
    # Получаем статус и счетчик добавлений
    cursor.execute("SELECT is_premium, total_added FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    is_premium = user[0]
    total_added = user[1]

    # ЛОГИКА ДЛЯ БЕСПЛАТНЫХ ПОЛЬЗОВАТЕЛЕЙ
    if not is_premium:
        # 1. Проверка на лимит активных игр (не более 3 одновременно)
        cursor.execute("SELECT COUNT(*) FROM tracked_games WHERE user_id = ?", (user_id,))
        count = cursor.fetchone()[0]
        if count >= 3:
            conn.close()
            await message.answer("🚫 <b>У тебя уже 3 активные игры (максимум для бесплатной версии).</b>\n\nУдали старую игру через /list и /remove, чтобы добавить новую, либо купи Премиум за 100 Stars: /buy", parse_mode="HTML")
            return

        # 2. Проверка на пожизненный лимит (всего не более 10 добавлений)
        if total_added >= 10:
            conn.close()
            await message.answer("🚫 <b>Ты исчерпал лимит бесплатных добавлений (10 игр).</b>\n\nЧтобы добавлять игры без ограничений, купи Премиум за 100 Stars: /buy", parse_mode="HTML")
            return

    try:
        parts = message.text.split()
        if len(parts) < 3:
            await message.answer("Неверный формат. Пример: <code>/add Cyberpunk 2077 15</code>", parse_mode="HTML")
            return
        
        target_price = float(parts[-1])
        game_title = " ".join(parts[1:-1])
        
        await message.answer(f"🔎 Ищу игру '<b>{game_title}</b>'...", parse_mode="HTML")
        game_id, current_price, clean_title = await search_game(game_title)
        
        if not game_id or current_price is None:
            await message.answer("Игра не найдена. Попробуй написать точное название на английском.", parse_mode="HTML")
            return

        # Умная логика
        if current_price <= target_price:
            await message.answer(f"🔥 <b>Ого!</b> Игра <b>{clean_title}</b> уже стоит <b>{current_price}$</b>, это дешевле твоей цели ({target_price}$)!\nСоветую брать прямо сейчас!", parse_mode="HTML")
        else:
            await message.answer(f"✅ Добавлено!\nИгра: <b>{clean_title}</b>\nТекущая цена: <b>{current_price}$</b>\nЯ сообщу, когда цена упадет до {target_price}$", parse_mode="HTML")

        # Сохраняем игру
        cursor.execute("INSERT INTO tracked_games VALUES (?, ?, ?, ?, ?)",
                       (user_id, str(game_id), clean_title, target_price, current_price))
        
        # Увеличиваем счетчик добавлений на 1 (только для бесплатных)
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
    # Обновляем статус на премиум
    cursor.execute("INSERT OR REPLACE INTO users (user_id, is_premium, total_added) VALUES (?, 1, 0)", (message.from_user.id,))
    conn.commit()
    conn.close()
    await message.answer("🎉 <b>Оплата прошла успешно!</b>\nТеперь у тебя Премиум-доступ. Все лимиты сняты. Добавляй сколько хочешь!", parse_mode="HTML")

# --- ФОНОВАЯ ПРОВЕРКА ЦЕН ---
async def check_prices():
    print("Проверяю цены...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, game_id, game_name, target_price, current_price FROM tracked_games")
    games = cursor.fetchall()

    for user_id, game_id, game_name, target_price, last_price in games:
        try:
            url = "https://www.cheapshark.com/api/1.0/deals"
            params = {"title": game_name, "pageSize": 1, "sortBy": "Price"}
            async with aiohttp.ClientSession(headers=HEADERS) as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data and isinstance(data, list) and len(data) > 0:
                            deal = data[0]
                            new_price = float(deal['salePrice'])
                            deal_id = deal['dealID']
                            
                            cursor.execute("UPDATE tracked_games SET current_price = ? WHERE user_id = ? AND game_id = ?", (new_price, user_id, game_id))
                            
                            if new_price <= target_price and new_price < last_price:
                                await bot.send_message(
                                    user_id, 
                                    f"🔥 <b>СКИДКА!</b>\nИгра: {game_name}\nЦена упала до: <b>{new_price}$</b> (твоя цель: {target_price}$)\nСсылка: https://www.cheapshark.com/redirect?dealID={deal_id}", 
                                    parse_mode="HTML"
                                )
        except Exception as e:
            print(f"Ошибка при проверке {game_name}: {e}")

    conn.commit()
    conn.close()

# --- ЗАПУСК ---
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
