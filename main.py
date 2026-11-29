import asyncio
import sqlite3
import os
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

# Получаем токен из переменных окружения Render
BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- ВЕБ-СЕРВЕР ДЛЯ RENDER (чтобы бот не выключался) ---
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
# -------------------------------------------------------

# --- РАБОТА С БАЗОЙ ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS tracked_games
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL)''')
    conn.commit()
    conn.close()

async def search_game(title: str):
    url = f"https://www.cheapshark.com/api/1.0/games?title={title}&limit=1"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status == 200:
                data = await response.json()
                if data:
                    return data[0]['gameID'], float(data[0]['cheapest'])
    return None, None

# --- КОМАНДЫ БОТА ---
@dp.message(Command("start"))
async def start_cmd(message: Message):
    text = (
        "Привет! Я — **Лови Скидку** 🎮\n\n"
        "Я помогаю не переплачивать за игры. Вот что я умею:\n"
        "🔎 Добавлять игры в отслеживание.\n"
        "🔔 Присылать уведомление, когда цена падает до нужной.\n\n"
        "**Как пользоваться:**\n"
        "Отправь команду: `/add Название_игры Твоя_цена`\n"
        "*Пример: `/add Cyberpunk 2077 15`* (я напишу, если цена упадет до 15$)\n\n"
        "Посмотреть список твоих игр: `/list`\n"
        "Удалить игру: `/remove ID_игры`"
    )
    await message.answer(text)

@dp.message(Command("add"))
async def add_game(message: Message):
    try:
        parts = message.text.split()
        if len(parts) < 3:
            await message.answer("Неверный формат. Пример: `/add Witcher 3 5`")
            return
        target_price = float(parts[-1])
        game_title = " ".join(parts[1:-1])
        
        await message.answer(f"🔎 Ищу игру '{game_title}'...")
        game_id, current_price = await search_game(game_title)
        
        if not game_id:
            await message.answer("Игра не найдена. Попробуй написать название на английском.")
            return

        conn = sqlite3.connect('games.db')
        cursor = conn.cursor()
        cursor.execute("INSERT INTO tracked_games VALUES (?, ?, ?, ?, ?)",
                       (message.from_user.id, game_id, game_title, target_price, current_price))
        conn.commit()
        conn.close()

        await message.answer(f"✅ Добавлено!\nИгра: {game_title}\nТекущая цена: {current_price}$\nЯ сообщу, когда цена упадет до {target_price}$")
    except ValueError:
        await message.answer("Ошибка в цене. Введи число, например: 15")

@dp.message(Command("list"))
async def list_games(message: Message):
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT rowid, game_name, target_price, current_price FROM tracked_games WHERE user_id = ?", (message.from_user.id,))
    games = cursor.fetchall()
    conn.close()

    if not games:
        await message.answer("У тебя пока нет отслеживаемых игр.")
        return

    text = "Твои игры:\n\n"
    for game in games:
        text += f"ID: {game[0]} | {game[1]}\nЦель: {game[2]}$ | Сейчас: {game[3]}$\n\n"
    await message.answer(text)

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
        await message.answer("Ошибка. Используй: `/remove ID_игры` (ID можно посмотреть в /list)")

# --- ФОНОВАЯ ПРОВЕРКА ЦЕН ---
async def check_prices():
    print("Проверяю цены...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, game_id, game_name, target_price, current_price FROM tracked_games")
    games = cursor.fetchall()

    for user_id, game_id, game_name, target_price, last_price in games:
        try:
            url = f"https://www.cheapshark.com/api/1.0/games?id={game_id}"
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        new_price = float(data['cheapestPrice']['price'])
                        cursor.execute("UPDATE tracked_games SET current_price = ? WHERE user_id = ? AND game_id = ?", (new_price, user_id, game_id))
                        
                        if new_price <= target_price and new_price < last_price:
                            await bot.send_message(user_id, f"🔥 **СКИДКА!**\nИгра: {game_name}\nЦена упала до: **{new_price}$** (твоя цель: {target_price}$)\nСсылка: https://www.cheapshark.com/redirect?dealID={data['deals'][0]['dealID']}")
        except Exception as e:
            print(f"Ошибка при проверке {game_name}: {e}")

    conn.commit()
    conn.close()

# --- ЗАПУСК ---
async def main():
    init_db()
    # Запускаем веб-сервер для Render
    await start_web_server()
    
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_prices, 'interval', seconds=7200) 
    scheduler.start()

    print("Бот запущен и работает!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
