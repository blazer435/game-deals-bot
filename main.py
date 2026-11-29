import asyncio
import sqlite3
import os
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Заголовки для CheapShark (обязательны для стабильной работы)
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

def init_db():
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS tracked_games
                      (user_id INTEGER, game_id TEXT, game_name TEXT, target_price REAL, current_price REAL)''')
    conn.commit()
    conn.close()

# --- ИСПРАВЛЕННЫЙ ПОИСК ИГРЫ ЧЕРЕЗ /deals ---
async def search_game(title: str):
    url = "https://www.cheapshark.com/api/1.0/deals"
    params = {"title": title, "pageSize": 5, "sortBy": "Price"}
    
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        try:
            async with session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data and isinstance(data, list) and len(data) > 0:
                        target = data[0]
                        game_id = target.get('gameID') or target.get('steamAppID') or target.get('title')
                        current_price = float(target.get('salePrice', 0))
                        clean_title = target.get('title', title)
                        return game_id, current_price, clean_title
                return None, None, None
        except Exception as e:
            print(f"Ошибка запроса к API: {e}")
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
        "Удалить игру: <code>/remove ID_игры</code>"
    )
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("add"))
async def add_game(message: Message):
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
            await message.answer("Игра не найдена. Попробуй написать точное название на английском (например, <i>Cyberpunk 2077</i> или <i>The Witcher 3: Wild Hunt</i>).", parse_mode="HTML")
            return

        conn = sqlite3.connect('games.db')
        cursor = conn.cursor()
        cursor.execute("INSERT INTO tracked_games VALUES (?, ?, ?, ?, ?)",
                       (message.from_user.id, str(game_id), clean_title, target_price, current_price))
        conn.commit()
        conn.close()

        await message.answer(f"✅ Добавлено!\nИгра: <b>{clean_title}</b>\nТекущая цена: <b>{current_price}$</b>\nЯ сообщу, когда цена упадет до {target_price}$", parse_mode="HTML")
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

# --- ПРОВЕРКА ЦЕН ---
async def check_prices():
    print("Проверяю цены...")
    conn = sqlite3.connect('games.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, game_id, game_name, target_price, current_price FROM tracked_games")
    games = cursor.fetchall()

    for user_id, game_id, game_name, target_price, last_price in games:
        try:
            url = "https://www.cheapshark.com/api/1.0/deals"
            # Добавили сортировку по цене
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
