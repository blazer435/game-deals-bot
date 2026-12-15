"""Лови Скидку — Telegram-бот слежения за ценами на игры."""
import asyncio
import html
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (BotCommand, BufferedInputFile, CallbackQuery, ErrorEvent, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, InlineQuery, InlineQueryResultArticle, InputTextMessageContent,
                           KeyboardButton, LabeledPrice, Message, PreCheckoutQuery, ReplyKeyboardMarkup)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import services as svc
from config import (
    ADMIN_IDS, BOT_TOKEN, CHANNEL_ID, CHANNEL_LANG, FREE_CHECK_SECONDS, FREE_SLOTS, PLANS,
    PREMIUM_CHECK_SECONDS, PREMIUM_SLOTS, PRO_CHECK_SECONDS, QUIZ_DAILY_FREE, QUIZ_DAILY_SUB,
    QUIZ_STREAK_FOR_PREMIUM, REF_FRIENDS_FOR_PREMIUM, REF_PREMIUM_DAYS, REGIONS,
    SENTRY_DSN, SLOT_COOLDOWN_FREE_H, SLOT_COOLDOWN_SUB_H, SMART_DROP, SUB_BONUS_SLOTS,
    SYNC_MAX_NEW_PER_RUN, TOP_FREE_LIMIT, TRIAL_DAYS, WISHLIST_MAX_IMPORT, format_price,
    steam_header_url, steam_link
)
from db import (backup_db, fmt_date, get_conn, get_tier, get_user, init_db, list_sales, max_slots, meta_get, meta_set,
                set_user_field)
from i18n import ALL_BUTTONS, BTN_TEXTS, t

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gamebot")

if SENTRY_DSN:
    try:
        import sentry_sdk
        sentry_sdk.init(dsn=SENTRY_DSN, traces_sample_rate=0.0)
    except ImportError:
        log.warning("SENTRY_DSN задан, но sentry-sdk не установлен")

if not BOT_TOKEN:
    raise SystemExit("Переменная окружения BOT_TOKEN не задана")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
BOT_USERNAME = ""
PAGE_SIZE = 8
LAST_MANUAL_REFRESH, LAST_SUPPORT, SUPPORT_MAP, LAST_ADMIN_ALERT = {}, {}, {}, {}
QUIZ_ROUNDS = {}
SUB_LINK = {"ts": 0.0, "url": None}
SUB_CACHE = {}

def channel_url() -> str:
    return "https://t.me" + "/" + "LoviSkidkuChannel"


async def is_channel_sub(user_id: int, force: bool = False) -> bool:
    if user_id in ADMIN_IDS:
        return True
    if not CHANNEL_ID:
        logging.warning("CHANNEL_ID не задан в Render!")
        return False
    now = time.time()
    if not force and user_id in SUB_CACHE and now - SUB_CACHE[user_id][1] < 300:
        return SUB_CACHE[user_id][0]
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID.strip(), user_id=user_id)
        ok = member.status in ("member", "administrator", "creator")
        SUB_CACHE[user_id] = (ok, now)
        logging.info(f"Статус подписки {user_id} в {CHANNEL_ID}: {member.status}")
        return ok
    except Exception as e:
        logging.error(f"Ошибка get_chat_member ({CHANNEL_ID}, {user_id}): {e}")
        return False


def sub_kb(lang: str, check_data: str = "check_sub:menu") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "sub_btn_channel"), url=channel_url())],
        [btn(t(lang, "sub_btn_check"), check_data)],
    ])


@dp.callback_query(F.data.startswith("check_sub:"))
async def check_sub_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    lang = get_user(uid)["lang"] or "ru"
    if not await is_channel_sub(uid, force=True):
        await callback.answer(t(lang, "sub_no_toast"), show_alert=True)
        return
    await callback.answer(t(lang, "sub_ok_toast"), show_alert=True)
    target = callback.data.split(":", 1)[1]
    if target == "top":
        await _send_deals_collection(callback.message, "top", uid_override=uid)
    if target == "top":
        await _send_deals_collection(callback.message, "top", uid_override=uid)

esc = html.escape

class AddGameStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_price = State()
    waiting_for_wishlist = State()

class SupportStates(StatesGroup):
    waiting_for_message = State()

# ======================================================================
#                              ХЕЛПЕРЫ
# ======================================================================
def a(url: str, text: str) -> str:
    return f'<a href="{esc(url or "", quote=True)}">{text}</a>'

def share_url(text: str, url: str) -> str:
    return f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(text)}"

def guess_lang(user) -> str:
    code = ((user.language_code if user else "") or "").lower()[:2]
    return "ru" if code in ("ru", "uk", "be", "kk", "ky", "uz", "hy", "az") else "en"

def is_private(m: Message) -> bool:
    return m.chat.type == "private"

def user_ctx(message: Message):
    if is_private(message):
        u = get_user(message.from_user.id, guess_lang(message.from_user))
        return u["lang"] or "ru", u["region"] or "by"
    return guess_lang(message.from_user), "by"

def region_name(region: str, lang: str) -> str:
    r = REGIONS.get(region, REGIONS["by"])
    return r["name_en"] if lang == "en" else r["name"]

def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)

def menu_filter(key: str):
    return F.text.in_(BTN_TEXTS[key])

def quiz_rank(xp: int, lang: str) -> str:
    if xp >= 1000: return "Легенда Steam 👑" if lang == "ru" else "Steam Legend 👑"
    if xp >= 400: return "Охотник за скидками 🔥" if lang == "ru" else "Deal Hunter 🔥"
    if xp >= 150: return "Опытный геймер 🎮" if lang == "ru" else "Pro Gamer 🎮"
    return "Новичок 🕹" if lang == "ru" else "Rookie 🕹"

async def alert_admins(text: str):
    now = time.time()
    if now - LAST_ADMIN_ALERT.get(text, 0) < 600:
        return
    LAST_ADMIN_ALERT[text] = now
    for admin in ADMIN_IDS:
        await safe_send(admin, f"⚠️ {esc(text)[:3500]}")

async def safe_send(chat_id, text: str, photo=None, reply_markup=None) -> bool:
    for _ in range(2):
        try:
            if photo:
                try:
                    file = BufferedInputFile(photo, "card.jpg") if isinstance(photo, (bytes, bytearray)) else photo
                    await bot.send_photo(chat_id, file, caption=text, parse_mode="HTML", reply_markup=reply_markup)
                    return True
                except (TelegramRetryAfter, TelegramForbiddenError):
                    raise
                except TelegramBadRequest:
                    pass
            await bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=reply_markup, disable_web_page_preview=True)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:
            return False
        except Exception as e:
            log.warning("send error to %s: %s", chat_id, e)
            return False
    return False

def recipients(flag_column: str = None, include_chats: bool = False):
    conn = get_conn()
    where = f"WHERE COALESCE({flag_column}, 1) = 1" if flag_column else ""
    users = conn.execute(f"SELECT user_id, lang, is_premium, premium_until, pro_until FROM users {where}").fetchall()
    out = [{"id": r["user_id"], "lang": r["lang"] or "ru", "tier": get_tier(r)} for r in users]
    if include_chats:
        out += [{"id": r["chat_id"], "lang": r["lang"] or "ru", "tier": "free"}
                for r in conn.execute("SELECT chat_id, lang FROM chats WHERE COALESCE(notify, 1) = 1")]
    conn.close()
    return out

async def broadcast(rows, texts: dict, photo=None) -> int:
    sponsor = meta_get("sponsor")
    sent = 0
    for r in rows:
        text = texts.get(r["lang"]) or texts["ru"]
        if sponsor and r["tier"] == "free":
            text += f"\n\n📢 <i>{t(r['lang'], 'ad_label')}:</i> {sponsor}"
        if await safe_send(r["id"], text, photo):
            sent += 1
        await asyncio.sleep(0.05)
    return sent

# ======================================================================
#                              КЛАВИАТУРЫ
# ======================================================================
def get_main_menu(lang: str) -> ReplyKeyboardMarkup:
    k = lambda key: KeyboardButton(text=t(lang, "menu_" + key))
    return ReplyKeyboardMarkup(keyboard=[
        [k("add"), k("list")],
        [k("top"), k("free")],
        [k("coop"), k("lowpc")],
        [k("quiz"), k("wish")],
        [k("ref"), k("store")],
        [k("premium"), k("support")],
    ], resize_keyboard=True)

def settings_kb(u) -> InlineKeyboardMarkup:
    lang, region = u["lang"] or "ru", u["region"] or "by"
    on = lambda v: 1 if v is None else v
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(t(lang, "btn_store_steam" if u["only_steam"] else "btn_store_all"), "toggle_store")],
        [btn(t(lang, "btn_region", name=region_name(region, lang)), "cycle_region")],
        [btn(t(lang, "btn_free_on" if on(u["notify_free"]) else "btn_free_off"), "toggle_free")],
        [btn(t(lang, "btn_digest_on" if on(u["notify_digest"]) else "btn_digest_off"), "toggle_digest")],
        [btn(t(lang, "btn_sales_on" if on(u["notify_sales"]) else "btn_sales_off"), "toggle_sales")],
        [btn(t(lang, "btn_lang"), "toggle_lang")],
    ])

def cancel_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[btn(t(lang, "cancel_btn"), "cancel_fsm")]])

def card_kb(lang: str, app_id: str, name: str, price_fmt: str):
    rows = []
    if app_id:
        rows.append([btn(t(lang, "btn_regions"), f"reg:{app_id}")])
        deep = f"https://t.me/{BOT_USERNAME}?start=add_{app_id}"
        rows.append([InlineKeyboardButton(text=t(lang, "btn_share_game"),
                                          url=share_url(t(lang, "share_game_text", name=name, price=price_fmt), deep))])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None

def ref_eligible(user_id: int) -> bool:
    conn = get_conn()
    u = conn.execute("SELECT referred_by FROM users WHERE user_id = ?", (user_id,)).fetchone()
    active = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ? AND rewarded = 1", (user_id,)).fetchone()["c"]
    conn.close()
    return bool(u and u["referred_by"]) or active >= 1

async def get_sub_link():
    if SUB_LINK["url"] and time.time() - SUB_LINK["ts"] < 3000:
        return SUB_LINK["url"]
    plan = PLANS["pro_sub"]
    try:
        url = await bot.create_invoice_link(
            title=plan["title"], description=plan["desc"], payload="pro_sub", provider_token="", currency="XTR",
            prices=[LabeledPrice(label=plan["title"], amount=plan["stars"])], subscription_period=2592000)
        SUB_LINK.update(url=url, ts=time.time())
        return url
    except Exception as e:
        log.warning("subscription link unavailable: %s", e)
        return None

def plans_kb(lang: str, eligible_ref: bool, sub_url) -> InlineKeyboardMarkup:
    rows = [
        [btn(t(lang, "btn_plan_prem30", stars=PLANS["prem_30"]["stars"]), "buy:prem_30")],
        [btn(t(lang, "btn_plan_prem90", stars=PLANS["prem_90"]["stars"]), "buy:prem_90")],
        [btn(t(lang, "btn_plan_pro30", stars=PLANS["pro_30"]["stars"]), "buy:pro_30")],
        [btn(t(lang, "btn_plan_pro365", stars=PLANS["pro_365"]["stars"]), "buy:pro_365")],
    ]
    if eligible_ref:
        rows.append([btn(t(lang, "btn_plan_proref", stars=PLANS["pro_30_ref"]["stars"]), "buy:pro_30_ref")])
    if sub_url:
        rows.append([InlineKeyboardButton(text=t(lang, "btn_plan_sub", stars=PLANS["pro_sub"]["stars"]), url=sub_url)])
    rows.append([
        btn(t(lang, "btn_donate", stars=PLANS["donate_15"]["stars"]), "buy:donate_15"),
        btn(t(lang, "btn_donate", stars=PLANS["donate_50"]["stars"]), "buy:donate_50")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# ======================================================================
#                              РЕФЕРАЛКА
# ======================================================================
async def activate_referral(user_id: int):
    conn = get_conn()
    row = conn.execute("SELECT referrer_id FROM referrals WHERE referred_id = ? AND rewarded = 0", (user_id,)).fetchone()
    if not row:
        conn.close()
        return
    referrer_id = row["referrer_id"]
    conn.execute("UPDATE referrals SET rewarded = 1 WHERE referred_id = ?", (user_id,))
    conn.execute("UPDATE users SET bonus_slots = COALESCE(bonus_slots, 0) + 1 WHERE user_id IN (?, ?)", (referrer_id, user_id))
    active = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ? AND rewarded = 1", (referrer_id,)).fetchone()["c"]
    gave_premium = active == REF_FRIENDS_FOR_PREMIUM
    if gave_premium:
        if REF_PREMIUM_DAYS == 0:
            conn.execute("UPDATE users SET is_premium = 1 WHERE user_id = ?", (referrer_id,))
        else:
            conn.execute("UPDATE users SET premium_until = MAX(COALESCE(premium_until, 0), ?) + ? WHERE user_id = ?",
                         (time.time(), REF_PREMIUM_DAYS * 86400, referrer_id))
            
    lang_ref = (conn.execute("SELECT lang FROM users WHERE user_id = ?", (referrer_id,)).fetchone() or {"lang": "ru"})["lang"] or "ru"
    lang_me = (conn.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,)).fetchone() or {"lang": "ru"})["lang"] or "ru"
    conn.commit()
    conn.close()
    
    text = t(lang_ref, "ref_notify_active", active=active, need=REF_FRIENDS_FOR_PREMIUM)
    if gave_premium:
        text += "\n\n" + (t(lang_ref, "ref_premium_forever") if REF_PREMIUM_DAYS == 0
                          else t(lang_ref, "ref_premium_days", days=REF_PREMIUM_DAYS, need=REF_FRIENDS_FOR_PREMIUM))
    await safe_send(referrer_id, text)
    await safe_send(user_id, t(lang_me, "ref_bonus_me"))

# ======================================================================
#                              ДОБАВЛЕНИЕ ИГРЫ
# ======================================================================
def verdict_line(lang: str, offer: "svc.Offer", region: str) -> str:
    vc = svc.verdict_code(offer.price, offer.initial, offer.cheapest_ever)
    if not vc:
        return ""
    low = format_price(offer.cheapest_ever, region) if offer.cheapest_ever else ""
    return "\n" + t(lang, "verdict_" + vc, low=low)

async def process_add_game(message: Message, user_id: int, game_title: str, target_price: float, prefetched=None):
    u = get_user(user_id)
    lang, tier = u["lang"] or "ru", get_tier(u)
    only_steam, region = bool(u["only_steam"]), u["region"] or "by"
    menu = get_main_menu(lang)

    if prefetched is None:
        await message.answer(t(lang, "searching", title=esc(game_title)), parse_mode="HTML")
        offer = await svc.search_game(game_title, only_steam=only_steam, region=region)
    else:
        offer = prefetched

    if not offer:
        hint = t(lang, "hint_only_steam") if only_steam else ""
        if region in ("ru", "kz", "ua"):
            hint += t(lang, "hint_region")
        await message.answer(t(lang, "not_found", hint=hint), parse_mode="HTML", reply_markup=menu)
        return

    price_fmt, targ_fmt = format_price(offer.price, region), format_price(target_price, region)
    title, sid = esc(offer.name), offer.steam_app_id or ""
    
    conn = get_conn()
    existing = conn.execute(
        "SELECT rowid AS rid FROM tracked_games WHERE user_id = ? AND (game_id = ? OR (? != '' AND steam_app_id = ?))",
        (user_id, str(offer.game_id), sid, sid)).fetchone()
        
    if existing:
        conn.execute("UPDATE tracked_games SET target_price = ?, current_price = ?, steam_app_id = ?, buy_url = ? WHERE rowid = ?",
                     (target_price, offer.price, sid, offer.link or "", existing["rid"]))
        conn.commit()
        conn.close()
        await safe_send(message.chat.id, t(lang, "updated", title=title, target=targ_fmt, price=price_fmt, store=esc(offer.store)),
                        steam_header_url(sid) or None, card_kb(lang, sid, offer.name, price_fmt))
        return

        is_sub = await is_channel_sub(user_id)
    count = conn.execute("SELECT COUNT(*) AS c FROM tracked_games WHERE user_id = ?", (user_id,)).fetchone()["c"]
    limit = max_slots(u, is_sub=is_sub)
    if count >= limit:
        conn.close()
        cd_rem = max(0, int((u["slot_cooldown_until"] or 0) - time.time()))
        cd_txt = t(lang, "slot_cooldown_note", hours=cd_rem // 3600, mins=(cd_rem % 3600) // 60) if cd_rem > 0 else ""
        if tier == "free" and not is_sub and CHANNEL_ID:
            msg_txt = t(lang, "slots_full_sub", count=count, limit=limit, cd=cd_txt,
                        bonus=SUB_BONUS_SLOTS, new_limit=limit + SUB_BONUS_SLOTS + (1 if cd_rem > 0 else 0))
            await message.answer(msg_txt, parse_mode="HTML", reply_markup=sub_kb(lang))
        else:
            await message.answer(t(lang, "slots_full", count=count, limit=limit) + cd_txt, parse_mode="HTML", reply_markup=menu)
        return

    conn.execute(
        "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url, hist_low, checks, week_price, added_ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
        (user_id, str(offer.game_id), offer.name, target_price, offer.price, sid, offer.link or "",
         min(x for x in (offer.cheapest_ever, offer.price) if x is not None), offer.price, time.time()))
    conn.execute("UPDATE users SET total_added = total_added + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

    note = ""
    if offer.cheapest_ever is not None:
        note = t(lang, "hist_note", low=format_price(offer.cheapest_ever, region))
        if target_price < offer.cheapest_ever:
            note += t(lang, "hist_note_wait")
            
    verdict = verdict_line(lang, offer, region)
    if offer.price <= target_price:
        caption = t(lang, "cheaper_now", title=title, price=price_fmt, store=esc(offer.store), target=targ_fmt,
                    note=note + verdict, link=a(offer.link, t(lang, "open_store")))
    else:
        caption = t(lang, "added", title=title, price=price_fmt, store=esc(offer.store), target=targ_fmt, note=note + verdict)
        
    if tier == "free":
        caption += "\n\n" + t(lang, "upsell_pro")

    await safe_send(message.chat.id, caption, steam_header_url(sid) or None, card_kb(lang, sid, offer.name, price_fmt))

    fresh = get_user(user_id)
    if tier == "free" and not fresh["trial_used"]:
        conn = get_conn()
        conn.execute("UPDATE users SET pro_until = ?, trial_used = 1 WHERE user_id = ?", (time.time() + TRIAL_DAYS * 86400, user_id))
        conn.commit()
        conn.close()
        await message.answer(t(lang, "trial_granted", days=TRIAL_DAYS, mins=PRO_CHECK_SECONDS // 60), parse_mode="HTML", reply_markup=menu)

    await activate_referral(user_id)

async def quick_add_app(message: Message, user_id: int, app_id: str):
    u = get_user(user_id)
    lang, region, only_steam = u["lang"] or "ru", u["region"] or "by", bool(u["only_steam"])
    async with svc.new_session() as session:
        offer = await svc.offer_from_steam_app(session, app_id, region, only_steam)
        if not offer:
            await message.answer(t(lang, "qadd_fail"), reply_markup=get_main_menu(lang))
            return
        target = round(offer.price * 0.85, 2) if offer.price > 0 else 0.0
        await process_add_game(message, user_id, offer.name, target, prefetched=offer)

# ======================================================================
#                              /START
# ======================================================================
@dp.message(CommandStart())
async def start_cmd(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    lang_guess = guess_lang(message.from_user)
    args = command.args or ""
    conn = get_conn()
    is_new = conn.execute("SELECT 1 FROM users WHERE user_id = ?", (uid,)).fetchone() is None
    referrer_id, add_app = None, None
    m_ref = re.match(r"ref_(\d+)$", args)
    m_add = re.match(r"add_(\d+)(?:_(\d+))?$", args)
    cand = int(m_ref.group(1)) if m_ref else (int(m_add.group(2)) if m_add and m_add.group(2) else None)
    if m_add:
        add_app = m_add.group(1)
    if is_new and cand and cand != uid and conn.execute("SELECT 1 FROM users WHERE user_id = ?", (cand,)).fetchone():
        referrer_id = cand
    conn.execute("INSERT OR IGNORE INTO users (user_id, referred_by, lang) VALUES (?, ?, ?)", (uid, referrer_id, lang_guess))
    if referrer_id:
        conn.execute("INSERT OR IGNORE INTO referrals (referred_id, referrer_id, created) VALUES (?, ?, ?)", (uid, referrer_id, time.time()))
    conn.commit()
    ref_lang = None
    if referrer_id:
        row = conn.execute("SELECT lang FROM users WHERE user_id = ?", (referrer_id,)).fetchone()
        ref_lang = row["lang"] or "ru"
    conn.close()
    if referrer_id:
        await safe_send(referrer_id, t(ref_lang, "ref_notify_new"))
    u = get_user(uid)
    lang = u["lang"] or "ru"
    if not is_private(message):
        await message.answer(t(lang, "group_start"), parse_mode="HTML")
        return
    await message.answer(t(lang, "start_text"), parse_mode="HTML", reply_markup=get_main_menu(lang))
    await message.answer(t(lang, "settings_hint"), reply_markup=settings_kb(u))
    if add_app:
        await quick_add_app(message, uid, add_app)

# ======================================================================
#                              ПОДДЕРЖКА
# ======================================================================
@dp.message(F.reply_to_message, F.from_user.id.in_(ADMIN_IDS))
async def admin_reply(message: Message):
    if message.text and message.text.startswith("/"):
        raise SkipHandler
    rep = message.reply_to_message
    uid = SUPPORT_MAP.get((message.chat.id, rep.message_id))
    if not uid:
        m = re.search(r"ID: (\d+)", rep.text or rep.caption or "")
        uid = int(m.group(1)) if m else None
    if not uid:
        raise SkipHandler
    lang = get_user(uid)["lang"] or "ru"
    kb = InlineKeyboardMarkup(inline_keyboard=[[btn(t(lang, "support_reply_btn"), "support_start")]])
    try:
        await bot.send_message(uid, t(lang, "support_reply_head"), parse_mode="HTML")
        await message.copy_to(uid, reply_markup=kb)
        await message.reply("✅")
    except Exception as e:
        await message.reply(f"❌ {e}")

async def _support_prompt(message: Message, state: FSMContext, lang: str, pay: bool = False):
    if not ADMIN_IDS:
        await message.answer(t(lang, "support_unavailable"))
        return
    await state.set_state(SupportStates.waiting_for_message)
    await message.answer(t(lang, "support_prompt") + (t(lang, "support_paynote") if pay else ""),
                         parse_mode="HTML", reply_markup=cancel_kb(lang))

@dp.message(Command("support"))
@dp.message(menu_filter("support"))
async def support_start(message: Message, state: FSMContext):
    await _support_prompt(message, state, user_ctx(message)[0])

@dp.message(Command("paysupport"))
async def paysupport_cmd(message: Message, state: FSMContext):
    await _support_prompt(message, state, user_ctx(message)[0], pay=True)

@dp.message(Command("terms"))
async def terms_cmd(message: Message):
    lang, _ = user_ctx(message)
    await message.answer(t(lang, "terms_text"), parse_mode="HTML")

@dp.callback_query(F.data == "support_start")
async def support_start_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _support_prompt(callback.message, state, get_user(callback.from_user.id)["lang"] or "ru")

@dp.message(SupportStates.waiting_for_message)
async def support_receive(message: Message, state: FSMContext):
    uid = message.from_user.id
    u = get_user(uid)
    lang, tier = u["lang"] or "ru", get_tier(u)
    if message.text and (message.text.startswith("/") or message.text in ALL_BUTTONS):
        await state.clear()
        await message.answer(t(lang, "support_cancelled"), reply_markup=get_main_menu(lang))
        return
    if time.time() - LAST_SUPPORT.get(uid, 0) < 30:
        await message.answer(t(lang, "support_wait"))
        return
    LAST_SUPPORT[uid] = time.time()
    await state.clear()
    badge = "🚀 PRO (приоритет)" if tier == "pro" else t("ru", "tier_" + tier)
    uname = f"@{message.from_user.username}" if message.from_user.username else "—"
    header = (f"🆘 Обращение · {badge}\nОт: {esc(message.from_user.full_name)} ({esc(uname)})\n"
              f"ID: {uid} · lang: {lang}\n\nОтветь реплаем на это или следующее сообщение.")
    delivered = 0
    for admin in ADMIN_IDS:
        try:
            h = await bot.send_message(admin, header, parse_mode="HTML")
            c = await message.copy_to(admin)
            SUPPORT_MAP[(admin, h.message_id)] = SUPPORT_MAP[(admin, c.message_id)] = uid
            delivered += 1
        except Exception as e:
            log.warning("support -> admin %s failed: %s", admin, e)
    await message.answer(t(lang, "support_sent" if delivered else "support_fail"), reply_markup=get_main_menu(lang))

# ======================================================================
#                              ДОБАВИТЬ ИГРУ (FSM)
# ======================================================================
@dp.message(menu_filter("add"))
async def btn_add_start(message: Message, state: FSMContext):
    lang = user_ctx(message)[0]
    await state.set_state(AddGameStates.waiting_for_title)
    await message.answer(t(lang, "add_prompt"), parse_mode="HTML", reply_markup=cancel_kb(lang))

@dp.callback_query(F.data == "cancel_fsm")
async def cancel_fsm_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = get_user(callback.from_user.id)["lang"] or "ru"
    try:
        await callback.message.edit_text(t(lang, "cancelled"))
    except TelegramBadRequest:
        pass
    await callback.answer()

@dp.message(AddGameStates.waiting_for_title)
async def fsm_receive_title(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang, region = u["lang"] or "ru", u["region"] or "by"
    if not message.text:
        await message.answer(t(lang, "send_text"))
        return
    if message.text.startswith("/") or message.text in ALL_BUTTONS:
        await state.clear()
        await message.answer(t(lang, "add_interrupted"), reply_markup=get_main_menu(lang))
        return
    symbol = REGIONS.get(region, REGIONS["by"])["symbol"]
    example = {"ru": "500", "kz": "3000", "ua": "250"}.get(region, "10")
    await state.update_data(game_title=message.text.strip())
    await state.set_state(AddGameStates.waiting_for_price)
    await message.answer(t(lang, "price_prompt", title=esc(message.text.strip()), symbol=symbol, example=example),
                         parse_mode="HTML", reply_markup=cancel_kb(lang))

@dp.message(AddGameStates.waiting_for_price)
async def fsm_receive_price(message: Message, state: FSMContext):
    lang = get_user(message.from_user.id)["lang"] or "ru"
    try:
        target = float(re.sub(r"[^\d.,]", "", (message.text or "").strip()).replace(",", "."))
        if target < 0:
            raise ValueError
    except ValueError:
        await message.answer(t(lang, "bad_price"), parse_mode="HTML")
        return
    data = await state.get_data()
    await state.clear()
    await process_add_game(message, message.from_user.id, data.get("game_title"), target)

@dp.message(Command("add"))
async def add_game_cmd(message: Message, state: FSMContext):
    await state.clear()
    lang = user_ctx(message)[0]
    parts = (message.text or "").split()
    if len(parts) < 3:
        await message.answer(t(lang, "add_usage"), parse_mode="HTML")
        return
    try:
        target = float(re.sub(r"[^\d.,]", "", parts[-1]).replace(",", "."))
    except ValueError:
        await message.answer(t(lang, "bad_price"), parse_mode="HTML")
        return
    await process_add_game(message, message.from_user.id, " ".join(parts[1:-1]), target)

# ======================================================================
#                              ИМПОРТ ВИШЛИСТА
# ======================================================================
def insert_tracked(conn, uid, game_id, name, target, price, app_id, link):
    conn.execute(
        "INSERT INTO tracked_games (user_id, game_id, game_name, target_price, current_price, steam_app_id, buy_url, hist_low, checks, week_price, added_ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)", (uid, game_id, name, target, price, app_id, link, price, price, time.time()))

@dp.message(Command("wishlist"))
@dp.message(menu_filter("wish"))
async def wishlist_start(message: Message, state: FSMContext):
    lang = user_ctx(message)[0]
    await state.set_state(AddGameStates.waiting_for_wishlist)
    await message.answer(t(lang, "wish_prompt"), parse_mode="HTML", reply_markup=cancel_kb(lang))

@dp.message(AddGameStates.waiting_for_wishlist)
async def wishlist_process(message: Message, state: FSMContext):
    user_id = message.from_user.id
    u = get_user(user_id)
    lang, tier, region = u["lang"] or "ru", get_tier(u), u["region"] or "by"
    menu = get_main_menu(lang)
    if not message.text:
        await message.answer(t(lang, "send_text"))
        return
    if message.text.startswith("/") or message.text in ALL_BUTTONS:
        await state.clear()
        await message.answer(t(lang, "import_interrupted"), reply_markup=menu)
        return
    profile_input = message.text.strip()
    await state.clear()
    conn = get_conn()
    tracked = conn.execute("SELECT steam_app_id FROM tracked_games WHERE user_id = ?", (user_id,)).fetchall()
    conn.close()
    tracked_ids = {r["steam_app_id"] for r in tracked if r["steam_app_id"]}
    limit = max_slots(u)
    available = max(0, limit - len(tracked))
    if available == 0:
        await message.answer(t(lang, "wish_slots_full", count=len(tracked), limit=limit), parse_mode="HTML", reply_markup=menu)
        return
    await message.answer(t(lang, "wish_loading"))
    games, err, total = await svc.parse_steam_wishlist(profile_input, region, tracked_ids, limit=min(WISHLIST_MAX_IMPORT, available * 2 + 5))
    if err:
        await message.answer("❌ " + t(lang, err), reply_markup=menu)
        return
    if not games:
        await message.answer(t(lang, "wish_all_added"), reply_markup=menu)
        return
    conn = get_conn()
    added, skipped = [], 0
    for _, app_id, name, price in games:
        if len(added) >= available:
            break
        if price is None or price <= 0:
            skipped += 1
            continue
        target = round(price * 0.8, 2)
        insert_tracked(conn, user_id, f"steam_{app_id}", name, target, price, app_id, steam_link(app_id))
        added.append((name, price, target))
    if added:
        conn.execute("UPDATE users SET total_added = total_added + ? WHERE user_id = ?", (len(added), user_id))
    conn.commit()
    conn.close()
    if not added:
        await message.answer(t(lang, "wish_nothing"), reply_markup=menu)
        return
    set_user_field(user_id, "steam_profile", profile_input)
    text = t(lang, "wish_done_head", n=len(added))
    for name, price, target in added[:25]:
        text += f"• {esc(name)} — {format_price(price, region)} → {format_price(target, region)}\n"
    if len(added) > 25:
        text += t(lang, "wish_more", n=len(added) - 25)
    if skipped:
        text += "\n" + t(lang, "wish_skipped", n=skipped)
    remaining = total - len(tracked_ids) - len(added) - skipped
    if tier == "free" and remaining > 0:
        text += "\n\n" + t(lang, "wish_left", n=remaining)
    if tier != "pro":
        text += "\n\n" + t(lang, "wish_autosync_hint")
    await message.answer(text, parse_mode="HTML", reply_markup=menu)
    await activate_referral(user_id)

async def sync_wishlists():
    try:
        conn = get_conn()
        users = conn.execute("SELECT * FROM users WHERE steam_profile IS NOT NULL AND COALESCE(pro_until, 0) > ?", (time.time(),)).fetchall()
        conn.close()
        for u in users:
            uid, region, lang = u["user_id"], u["region"] or "by", u["lang"] or "ru"
            conn = get_conn()
            skip = {r["steam_app_id"] for r in conn.execute("SELECT steam_app_id FROM tracked_games WHERE user_id = ?", (uid,)) if r["steam_app_id"]}
            skip |= {r["steam_app_id"] for r in conn.execute("SELECT steam_app_id FROM wishlist_ignored WHERE user_id = ?", (uid,))}
            conn.close()
            games, err, _ = await svc.parse_steam_wishlist(u["steam_profile"], region, skip, SYNC_MAX_NEW_PER_RUN, background=True)
            if err or not games:
                continue
            conn = get_conn()
            added = []
            for _, app_id, name, price in games:
                if price and price > 0:
                    insert_tracked(conn, uid, f"steam_{app_id}", name, round(price * 0.8, 2), price, app_id, steam_link(app_id))
                    added.append(name)
            conn.commit()
            conn.close()
            if added:
                await safe_send(uid, t(lang, "sync_added", n=len(added), names="\n".join(f"• {esc(n)}" for n in added[:10])))
    except Exception as e:
        log.exception("sync_wishlists error")
        await alert_admins(f"sync_wishlists: {e}")

# ======================================================================
#                              СПИСОК ИГР
# ======================================================================
async def build_games_list_view(user_id: int, page: int = 0):
    u = get_user(user_id)
    lang, region = u["lang"] or "ru", u["region"] or "by"
    conn = get_conn()
    games = conn.execute("SELECT rowid AS rid, game_name, target_price, current_price, buy_url FROM tracked_games WHERE user_id = ? ORDER BY rowid",
                         (user_id,)).fetchall()
    conn.close()
    if not games:
        return None, None
    pages = (len(games) - 1) // PAGE_SIZE + 1
    page = max(0, min(page, pages - 1))
    text = t(lang, "list_head", n=len(games), page=page + 1, pages=pages)
    buttons = [[btn(t(lang, "btn_refresh"), "refresh_prices")]]
    for g in games[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]:
        link = f" — {a(g['buy_url'], t(lang, 'shop'))}" if g["buy_url"] else ""
        text += f"• {esc(g['game_name'])}{link}\n   " + t(lang, "list_goal", target=format_price(g["target_price"], region),
                                                          cur=format_price(g["current_price"], region)) + "\n\n"
        buttons.append([btn(t(lang, "btn_delete", name=g["game_name"][:22]), f"del:{g['rid']}:{page}")])
    nav = ([btn("◀️", f"list:{page - 1}")] if page > 0 else []) + ([btn("▶️", f"list:{page + 1}")] if page < pages - 1 else [])
    if nav:
        buttons.append(nav)
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)

@dp.message(Command("list"))
@dp.message(menu_filter("list"))
async def list_games(message: Message):
    lang = user_ctx(message)[0]
    text, kb = await build_games_list_view(message.from_user.id)
    if not text:
        await message.answer(t(lang, "list_empty"), reply_markup=get_main_menu(lang))
        return
    await message.answer(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)

@dp.callback_query(F.data.startswith("list:"))
async def list_page_callback(callback: CallbackQuery):
    text, kb = await build_games_list_view(callback.from_user.id, int(callback.data.split(":")[1]))
    await callback.answer()
    if text:
        try:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
        except TelegramBadRequest:
            pass

@dp.callback_query(F.data.startswith("del:"))
async def delete_game_callback(callback: CallbackQuery):
    _, rowid, page = callback.data.split(":")
    uid = callback.from_user.id
    u = get_user(uid)
    lang, tier = u["lang"] or "ru", get_tier(u)
    conn = get_conn()
    row = conn.execute("SELECT steam_app_id FROM tracked_games WHERE rowid = ? AND user_id = ?", (int(rowid), uid)).fetchone()
    if row and row["steam_app_id"]:
        conn.execute("INSERT OR IGNORE INTO wishlist_ignored (user_id, steam_app_id) VALUES (?, ?)", (uid, row["steam_app_id"]))
    conn.execute("DELETE FROM tracked_games WHERE rowid = ? AND user_id = ?", (int(rowid), uid))
    if tier == "free":
        is_sub = await is_channel_sub(uid)
        cd_hours = SLOT_COOLDOWN_SUB_H if is_sub else SLOT_COOLDOWN_FREE_H
        conn.execute("UPDATE users SET slot_cooldown_until = ? WHERE user_id = ?", (time.time() + cd_hours * 3600, uid))
    conn.commit()
    conn.close()
    await callback.answer(t(lang, "game_deleted"))
    text, kb = await build_games_list_view(uid, int(page))
    try:
        if not text:
            await callback.message.edit_text(t(lang, "list_empty_after"))
        else:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    except TelegramBadRequest:
        pass

# ======================================================================
#                              УВЕДОМЛЕНИЯ И ПРОВЕРКА ЦЕН
# ======================================================================
async def notify_drop(uid, lang, name, sid, new_price, last_price, target, store, link, region, tier, kind, initial=None):
    new_fmt = format_price(new_price, region)
    if kind == "hist":
        reason = t(lang, "reason_hist", price=new_fmt)
    elif kind == "target":
        reason = t(lang, "reason_target", price=new_fmt, target=format_price(target, region))
    else:
        reason = t(lang, "reason_drop", pct=round((1 - new_price / last_price) * 100) if last_price else 0, price=new_fmt)
    caption = t(lang, "alert_text", title=esc(name), store=esc(store), reason=reason, link=a(link, t(lang, "alert_link")))
    if tier == "free":
        caption += "\n\n" + t(lang, "alert_upsell")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=t(lang, "alert_share_btn"), url=share_url(t(lang, "alert_share_text", title=name, price=new_fmt, store=store), link or "https://t.me"))]])
    photo = None
    if sid:
        old_fmt = format_price(initial, region) if initial and initial > new_price else ""
        disc = round((1 - new_price / initial) * 100) if initial and initial > new_price else 0
        photo = await svc.render_card(sid, new_fmt, old_fmt, disc, store) or steam_header_url(sid) or None
    await safe_send(uid, caption, photo, kb)

async def check_prices(mode: str = "regular"):
    try:
        log.info("Проверка цен (%s)...", mode)
        if mode == "pro":
            cond = "COALESCE(u.pro_until, 0) > ?"
            params = (time.time(),)
        elif mode == "premium":
            cond = "(COALESCE(u.is_premium, 0) = 1 OR COALESCE(u.premium_until, 0) > ?) AND COALESCE(u.pro_until, 0) <= ?"
            now = time.time()
            params = (now, now)
        else:
            cond = "COALESCE(u.is_premium, 0) = 0 AND COALESCE(u.premium_until, 0) <= ? AND COALESCE(u.pro_until, 0) <= ?"
            now = time.time()
            params = (now, now)       
        conn = get_conn()
        rows = conn.execute(
            f'''SELECT t.rowid AS rid, t.user_id, t.game_id, t.game_name, t.target_price, t.current_price, t.steam_app_id,
            t.hist_low, COALESCE(t.checks, 0) AS checks,
            COALESCE(u.only_steam, 0) AS only_steam, COALESCE(u.region, 'by') AS region, COALESCE(u.lang, 'ru') AS lang,
            COALESCE(u.is_premium, 0) AS is_premium, COALESCE(u.premium_until, 0) AS premium_until,
            COALESCE(u.pro_until, 0) AS pro_until
            FROM tracked_games t LEFT JOIN users u ON t.user_id = u.user_id WHERE {cond}''', params).fetchall()
        conn.close()
        results = {}
        for r in rows:
            results.setdefault((str(r["game_id"]), r["steam_app_id"] or "", r["region"], bool(r["only_steam"])), None)
        sem = asyncio.Semaphore(3)
        async with svc.new_session() as session:
            async def work(key):
                async with sem:
                    try:
                        results[key] = await svc.fetch_best_price(session, key[0], key[1], key[2], key[3], background=True)
                    except Exception as e:
                        log.warning("price check failed %s: %s", key, e)
            await asyncio.gather(*(work(k) for k in results))
            
        updates, alerts = [], []
        for r in rows:
            offer = results.get((str(r["game_id"]), r["steam_app_id"] or "", r["region"], bool(r["only_steam"])))
            if not offer:
                continue
            last = r["current_price"] or 0
            prev_low = r["hist_low"]
            new_low = min(x for x in (prev_low, offer.price) if x is not None)
            updates.append((offer.price, offer.link, new_low, r["rid"]))
            known_low = offer.cheapest_ever if offer.cheapest_ever is not None else (prev_low if r["checks"] >= 4 else None)
            is_hist = offer.price > 0 and known_low is not None and offer.price < last and offer.price <= known_low + 0.005
            hit_target = offer.price <= r["target_price"]
            smart = mode == "pro" and last > 0 and offer.price <= last * (1 - SMART_DROP)
            if offer.price < last and (is_hist or hit_target or smart):
                alerts.append((r, offer, last, "hist" if is_hist else ("target" if hit_target else "smart")))
                
        conn = get_conn()
        conn.executemany("UPDATE tracked_games SET current_price = ?, buy_url = ?, hist_low = ?, checks = COALESCE(checks, 0) + 1 WHERE rowid = ?", updates)
        conn.commit()
        conn.close()
        for r, offer, last, kind in alerts:
            await notify_drop(r["user_id"], r["lang"], r["game_name"], offer.steam_app_id or r["steam_app_id"], offer.price, last,
                              r["target_price"], offer.store, offer.link, r["region"], get_tier(r), kind, offer.initial)
            await asyncio.sleep(0.05)
    except Exception as e:
        log.exception("check_prices error")
        await alert_admins(f"check_prices({mode}): {e}")

@dp.callback_query(F.data == "refresh_prices")
async def refresh_prices_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    u = get_user(uid)
    lang, region, only_steam = u["lang"] or "ru", u["region"] or "by", bool(u["only_steam"])
    now = time.time()
    if now - LAST_MANUAL_REFRESH.get(uid, 0) < 60:
        await callback.answer(t(lang, "list_wait", sec=int(60 - (now - LAST_MANUAL_REFRESH[uid]))), show_alert=True)
        return
    LAST_MANUAL_REFRESH[uid] = now
    await callback.answer(t(lang, "list_updating"))
    conn = get_conn()
    games = conn.execute("SELECT rowid AS rid, game_id, game_name, target_price, current_price, steam_app_id FROM tracked_games WHERE user_id = ?", (uid,)).fetchall()
    updated, alerts = 0, []
    async with svc.new_session() as session:
        for g in games:
            try:
                offer = await svc.fetch_best_price(session, g["game_id"], g["steam_app_id"], region, only_steam)
                if not offer:
                    continue
                conn.execute("UPDATE tracked_games SET current_price = ?, buy_url = ? WHERE rowid = ?", (offer.price, offer.link, g["rid"]))
                updated += 1
                if offer.price < (g["current_price"] or 0) and offer.price <= g["target_price"]:
                    alerts.append((g, offer))
            except Exception as e:
                log.warning("manual refresh %s: %s", g["game_name"], e)
    conn.commit()
    conn.close()
    for g, offer in alerts:
        await notify_drop(uid, lang, g["game_name"], offer.steam_app_id, offer.price, g["current_price"], g["target_price"],
                          offer.store, offer.link, region, get_tier(u), "target", offer.initial)
    text, kb = await build_games_list_view(uid)
    if text:
        try:
            await callback.message.edit_text(text + t(lang, "list_updated", n=updated), parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
        except TelegramBadRequest:
            pass

# ======================================================================
#                              ТОП СКИДОК
# ======================================================================
def deals_list_text(lang: str, region: str, deals, head_key: str = "top_head") -> str:
    text = t(lang, head_key, region=region_name(region, lang))
    for d in deals:
        if d["discount"] > 0:
            text += t(lang, "top_item", title=esc(d["title"]), disc=d["discount"], price=format_price(d["final"], region),
                        old=format_price(d["initial"], region), link=a(d["url"], t(lang, "open")))
        else:
            text += f"• {esc(d['title'])}\n   {format_price(d['final'], region)} · {a(d['url'], t(lang, 'open'))}\n\n"
    return text

async def _send_deals_collection(message: Message, kind: str, uid_override: int = None):
    uid = uid_override or message.from_user.id
    lang, region = user_ctx(message) if not uid_override else (get_user(uid)["lang"] or "ru", get_user(uid)["region"] or "by")
    load_key = {"top": "top_loading", "coop": "coop_loading", "lowpc": "lowpc_loading"}[kind]
    head_key = {"top": "top_head", "coop": "coop_head", "lowpc": "lowpc_head"}[kind]
    await message.answer(t(lang, load_key))
    deals = await (svc.fetch_top_deals(region) if kind == "top" else svc.fetch_curated_deals(kind, region))
    if not deals:
        await message.answer(t(lang, "top_fail"))
        return

    locked_count = 0
    if kind == "top" and (is_private(message) or uid_override):
        u = get_user(uid)
        if get_tier(u) == "free" and not await is_channel_sub(uid):
            locked_count = max(0, len(deals) - TOP_FREE_LIMIT)
            deals = deals[:TOP_FREE_LIMIT]

    buttons = [[btn(t(lang, "btn_track", title=d["title"][:24]), f"qadd:{d['app_id']}")] for d in deals] if (is_private(message) or uid_override) else []
    body = deals_list_text(lang, region, deals, head_key) + (t(lang, "top_foot") if buttons else "")
    if locked_count > 0:
        body += t(lang, "top_sub_lock", hidden=locked_count)
        buttons.append([InlineKeyboardButton(text=t(lang, "sub_btn_channel"), url=channel_url())])
        buttons.append([btn(t(lang, "sub_btn_check"), "check_sub:top")])

    await message.answer(body, parse_mode="HTML",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None,
                         disable_web_page_preview=True)

@dp.message(Command("top"))
@dp.message(menu_filter("top"))
async def top_deals_cmd(message: Message):
    await _send_deals_collection(message, "top")

@dp.message(menu_filter("coop"))
async def coop_deals_cmd(message: Message):
    await _send_deals_collection(message, "coop")

@dp.message(menu_filter("lowpc"))
async def lowpc_deals_cmd(message: Message):
    await _send_deals_collection(message, "lowpc")

@dp.callback_query(F.data.startswith("qadd:"))
async def quick_add_from_top_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    lang = get_user(uid)["lang"] or "ru"
    await callback.answer(t(lang, "qadd_toast"))
    await quick_add_app(callback.message, uid, callback.data.split(":", 1)[1])

# ======================================================================
#                              ВИКТОРИНА
# ======================================================================
async def _send_quiz_round(chat_id: int, user_id: int):
    u = get_user(user_id)
    lang, tier = u["lang"] or "ru", get_tier(u)
    if tier == "free":
        is_sub = await is_channel_sub(user_id)
        daily_limit = QUIZ_DAILY_SUB if is_sub else QUIZ_DAILY_FREE
        today_str = time.strftime("%Y-%m-%d", time.gmtime())
        used = (u["quiz_daily_used"] or 0) if (u["quiz_day"] or "") == today_str else 0
        if used >= daily_limit:
            hint = (t(lang, "quiz_limit_sub_hint", sub_limit=QUIZ_DAILY_SUB) if (not is_sub and CHANNEL_ID)
                    else t(lang, "quiz_limit_prem_hint"))
            kb = sub_kb(lang) if (not is_sub and CHANNEL_ID) else None
            await bot.send_message(chat_id, t(lang, "quiz_daily_limit", used=used, limit=daily_limit, hint=hint),
                                   parse_mode="HTML", reply_markup=kb)
            return
        set_user_field(user_id, "quiz_day", today_str)
        set_user_field(user_id, "quiz_daily_used", used + 1)

    rnd = await svc.fetch_quiz_round()
    if not rnd:
        await bot.send_message(chat_id, t(lang, "quiz_fail"), reply_markup=get_main_menu(lang))
        return
    rid = uuid.uuid4().hex[:8]
    QUIZ_ROUNDS[rid] = {"uid": user_id, "answer": rnd["app_id"], "title": rnd["title"], "ts": time.time()}
    if len(QUIZ_ROUNDS) > 500:
        QUIZ_ROUNDS.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn(title[:32], f"qz:{rid}:{aid}")] for aid, title in rnd["options"]
    ])
    xp, streak = u["quiz_xp"] or 0, u["quiz_streak"] or 0
    cap = t(lang, "quiz_caption", rank=quiz_rank(xp, lang), xp=xp, streak=streak, need=QUIZ_STREAK_FOR_PREMIUM)
    await safe_send(chat_id, cap, rnd["photo"], kb)

@dp.message(Command("quiz"))
@dp.message(menu_filter("quiz"))
async def quiz_cmd(message: Message):
    lang = user_ctx(message)[0]
    await message.answer(t(lang, "quiz_loading"))
    await _send_quiz_round(message.chat.id, message.from_user.id)

@dp.callback_query(F.data == "quiz_next")
async def quiz_next_cb(callback: CallbackQuery):
    await callback.answer()
    await _send_quiz_round(callback.message.chat.id, callback.from_user.id)

@dp.callback_query(F.data.startswith("qz:"))
async def quiz_answer_cb(callback: CallbackQuery):
    _, rid, chosen_id = callback.data.split(":", 2)
    uid = callback.from_user.id
    u = get_user(uid)
    lang = u["lang"] or "ru"
    rnd = QUIZ_ROUNDS.pop(rid, None)
    if not rnd or rnd["uid"] != uid:
        await callback.answer(t(lang, "quiz_expired"), show_alert=True)
        return
    conn = get_conn()
    xp = u["quiz_xp"] or 0
    streak = u["quiz_streak"] or 0
    best = u["quiz_best"] or 0
    if chosen_id == rnd["answer"]:
        xp += 25
        streak += 1
        best = max(best, streak)
        won_prize = False
        if streak >= QUIZ_STREAK_FOR_PREMIUM:
            streak = 0
            won_prize = True
            cur_prem = u["premium_until"] or 0
            conn.execute("UPDATE users SET premium_until = ? WHERE user_id = ?", (max(time.time(), cur_prem) + 3 * 86400, uid))
        conn.execute("UPDATE users SET quiz_xp = ?, quiz_streak = ?, quiz_best = ? WHERE user_id = ?", (xp, streak, best, uid))
        conn.commit()
        conn.close()
        res_text = t(lang, "quiz_win", title=esc(rnd["title"]), xp=xp, rank=quiz_rank(xp, lang), streak=streak, need=QUIZ_STREAK_FOR_PREMIUM)
        if won_prize:
            res_text += t(lang, "quiz_prize", need=QUIZ_STREAK_FOR_PREMIUM)
    else:
        conn.execute("UPDATE users SET quiz_streak = 0 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        res_text = t(lang, "quiz_lose", title=esc(rnd["title"]), best=best)
        
    await callback.answer()
    next_kb = InlineKeyboardMarkup(inline_keyboard=[[btn(t(lang, "quiz_next"), "quiz_next")]])
    try:
        await callback.message.edit_caption(caption=res_text, parse_mode="HTML", reply_markup=next_kb)
    except TelegramBadRequest:
        await callback.message.answer(res_text, parse_mode="HTML", reply_markup=next_kb)

# ======================================================================
#                              РАЗДАЧИ
# ======================================================================
def freebie_text(lang: str, item: dict, head: str = "") -> str:
    worth = t(lang, "freebie_worth", worth=esc(item["worth"])) if item.get("worth") else ""
    until = "\n" + t(lang, "freebie_until", end=esc(item["end"])) if item.get("end") else ""
    return (f"{head}{esc(item['title'])}{worth}\n{t(lang, 'freebie_store')}: {esc(item['store'])}{until}\n"
            f"👉 {a(item['url'], t(lang, 'freebie_take'))}")

@dp.message(Command("free"))
@dp.message(menu_filter("free"))
async def free_games_cmd(message: Message):
    lang = user_ctx(message)[0]
    await message.answer(t(lang, "free_loading"))
    freebies = await svc.fetch_free_games()
    if not freebies:
        await message.answer(t(lang, "free_none"))
        return
    await message.answer(t(lang, "free_head") + "\n\n".join(freebie_text(lang, i, "• ") for i in freebies[:8]),
                         parse_mode="HTML", disable_web_page_preview=True)

VK_TOKEN = os.environ.get("VK_TOKEN", "").strip()
VK_GROUP_ID = os.environ.get("VK_GROUP_ID", "").strip().lstrip("-")
VK_API_BASE = "https://api." + "vk.com" + "/method/"

def _clean_html_for_vk(raw_html: str) -> str:
    txt = re.sub(r'<a\s+href="([^"]+)"[^>]*>([^<]+)</a>', r'\2 (\1)', raw_html)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = html.unescape(txt)
    txt = txt.replace("@LoviSkidkuNowBot", "https://t.me" + "/" + "LoviSkidkuNowBot")
    txt = txt.replace("@LoviSkidkuChannel", "https://t.me" + "/" + "LoviSkidkuChannel")
    return txt.strip()

async def post_vk(text: str, photo=None):
    if not VK_TOKEN or not VK_GROUP_ID:
        return
    clean_text = _clean_html_for_vk(text)
    owner_id = f"-{VK_GROUP_ID}"
    try:
        async with aiohttp.ClientSession() as session:
            attachments = ""
            if photo:
                img_bytes = None
                if isinstance(photo, (bytes, bytearray)):
                    img_bytes = bytes(photo)
                elif isinstance(photo, str) and photo.startswith("http"):
                    async with session.get(photo, timeout=15) as r:
                        if r.status == 200:
                            img_bytes = await r.read()
                if img_bytes:
                    up_srv = await (await session.get(
                        VK_API_BASE + "photos.getWallUploadServer",
                        params={"group_id": VK_GROUP_ID, "access_token": VK_TOKEN, "v": "5.199"}
                    )).json()
                    upload_url = up_srv.get("response", {}).get("upload_url")
                    if upload_url:
                        form = aiohttp.FormData()
                        form.add_field("photo", img_bytes, filename="card.jpg", content_type="image/jpeg")
                        up_res = await (await session.post(upload_url, data=form)).json()
                        saved = await (await session.post(
                            VK_API_BASE + "photos.saveWallPhoto",
                            data={
                                "group_id": VK_GROUP_ID,
                                "photo": up_res.get("photo", ""),
                                "server": up_res.get("server", ""),
                                "hash": up_res.get("hash", ""),
                                "access_token": VK_TOKEN,
                                "v": "5.199",
                            }
                        )).json()
                        items = saved.get("response") or []
                        if items:
                            attachments = f"photo{items[0]['owner_id']}_{items[0]['id']}"

            res = await (await session.post(
                VK_API_BASE + "wall.post",
                data={
                    "owner_id": owner_id,
                    "from_group": 1,
                    "message": clean_text,
                    "attachments": attachments,
                    "access_token": VK_TOKEN,
                    "v": "5.199",
                }
            )).json()
            if "error" in res:
                log.warning("VK wall.post error: %s", res["error"])
            else:
                log.info("Пост успешно опубликован во ВК (post_id=%s)", res.get("response", {}).get("post_id"))
    except Exception as e:
        log.warning("post_vk failed: %s", e)

async def post_channel(text: str, photo=None):
    if CHANNEL_ID:
        await safe_send(CHANNEL_ID, text, photo)
    await post_vk(text, photo)

async def check_freebies():
    try:
        freebies = await svc.fetch_free_games(force=True)
        if not freebies:
            return
        conn = get_conn()
        seeded = conn.execute("SELECT COUNT(*) AS c FROM sent_freebies").fetchone()["c"] > 0
        new = []
        for it in freebies:
            if conn.execute("SELECT 1 FROM sent_freebies WHERE deal_id = ?", (it["id"],)).fetchone():
                continue
            conn.execute("INSERT INTO sent_freebies (deal_id) VALUES (?)", (it["id"],))
            new.append(it)
        conn.commit()
        conn.close()
        if not seeded or not new:
            return
        rows = recipients("notify_free", include_chats=True)
        for it in new:
            texts = {lg: freebie_text(lg, it, t(lg, "freebie_new")) for lg in ("ru", "en")}
            await broadcast(rows, texts, it.get("image"))
            await post_channel(texts.get(CHANNEL_LANG) or texts["ru"], it.get("image"))
    except Exception as e:
        log.exception("check_freebies error")
        await alert_admins(f"check_freebies: {e}")

async def channel_top_deals():
    if not CHANNEL_ID:
        return
    try:
        deals = await svc.fetch_top_deals("by")
        if deals:
            short_deals = deals[:6]
            photo = None
            for item in short_deals:
                aid = item.get("app_id")
                if not aid:
                    continue
                photo = await svc.render_card(
                    aid,
                    format_price(item["final"], "by"),
                    format_price(item["initial"], "by"),
                    item["discount"],
                    "Steam",
                )
                if photo:
                    break
            if not photo:
                for item in short_deals:
                    if item.get("app_id"):
                        photo = steam_header_url(item["app_id"])
                        break
            caption = deals_list_text(CHANNEL_LANG, "by", short_deals) + f"\n🤖 @{BOT_USERNAME}"
            await post_channel(caption[:1020], photo=photo)
    except Exception as e:
        log.exception("channel_top_deals error")
        await alert_admins(f"channel_top_deals: {e}")

# ======================================================================
#                              ДАЙДЖЕСТ И РАСПРОДАЖИ
# ======================================================================
async def weekly_digest():
    try:
        conn = get_conn()
        users = conn.execute("SELECT user_id, lang, region, is_premium, premium_until, pro_until FROM users WHERE COALESCE(notify_digest, 1) = 1").fetchall()
        conn.close()
        free_items = await svc.fetch_free_games()
        sponsor = meta_get("sponsor")
        for u in users:
            uid, lang, region = u["user_id"], u["lang"] or "ru", u["region"] or "by"
            conn = get_conn()
            games = conn.execute("SELECT game_name, current_price, week_price, target_price FROM tracked_games WHERE user_id = ?", (uid,)).fetchall()
            conn.execute("UPDATE tracked_games SET week_price = current_price WHERE user_id = ?", (uid,))
            conn.commit()
            conn.close()
            text = t(lang, "digest_head")
            drops = sorted([((g["week_price"] - g["current_price"]) / g["week_price"], g) for g in games
                            if g["week_price"] and g["current_price"] is not None and g["current_price"] < g["week_price"] - 0.001],
                           key=lambda x: -x[0])[:5]
            if drops:
                text += "\n\n" + t(lang, "digest_drops")
                for pct, g in drops:
                    text += f"\n• {esc(g['game_name'])}: {format_price(g['week_price'], region)} → {format_price(g['current_price'], region)} (−{round(pct * 100)}%)"
            near = sorted([g for g in games if g["current_price"] and g["current_price"] > g["target_price"]],
                          key=lambda g: (g["current_price"] - g["target_price"]) / g["current_price"])[:3]
            if near:
                text += "\n\n" + t(lang, "digest_near")
                for g in near:
                    text += "\n• " + t(lang, "digest_near_item", name=esc(g["game_name"]), cur=format_price(g["current_price"], region),
                                        target=format_price(g["target_price"], region))
            if not games:
                text += "\n\n" + t(lang, "digest_nogames")
            deals = (await svc.fetch_top_deals(region))[:3]
            photo = None
            if deals:
                text += "\n\n" + t(lang, "digest_top")
                for d in deals:
                    text += f"\n• {esc(d['title'])} (−{d['discount']}%) — {format_price(d['final'], region)}"
                top_d = deals[0]
                if top_d.get("app_id"):
                    photo = await svc.render_card(
                        top_d["app_id"],
                        format_price(top_d["final"], region),
                        format_price(top_d["initial"], region),
                        top_d["discount"],
                        "Steam",
                    ) or steam_header_url(top_d["app_id"])
            if free_items:
                text += "\n\n" + t(lang, "digest_free") + "".join(f"\n• {esc(i['title'])} ({esc(i['store'])})" for i in free_items[:3])
            text += "\n\n" + t(lang, "digest_foot")
            if sponsor and get_tier(u) == "free":
                text += f"\n\n📢 {t(lang, 'ad_label')}: {sponsor}"
            await safe_send(uid, text, photo=photo)
            await asyncio.sleep(0.05)
    except Exception as e:
        log.exception("weekly_digest error")
        await alert_admins(f"weekly_digest: {e}")

async def check_sales():
    try:
        today = datetime.now(timezone.utc).date()
        conn = get_conn()
        for ev in list_sales():
            days = (ev["start"] - today).days
            if days not in (3, 0):
                continue
            key = f"{ev['en']}:{ev['start']}:{days}"
            if conn.execute("SELECT 1 FROM sale_notified WHERE key = ?", (key,)).fetchone():
                continue
            conn.execute("INSERT INTO sale_notified (key) VALUES (?)", (key,))
            conn.commit()
            users = conn.execute("SELECT user_id, lang, region FROM users WHERE COALESCE(notify_sales, 1) = 1").fetchall()
            for u in users:
                lang, region = u["lang"] or "ru", u["region"] or "by"
                name = ev["en" if lang == "en" else "ru"]
                text = (t(lang, "sale_soon", name=name, days=days, date=ev["start"].strftime("%d.%m")) if days
                        else t(lang, "sale_start", name=name, end=ev["end"].strftime("%d.%m")))
                games = conn.execute("SELECT game_name, current_price, target_price FROM tracked_games WHERE user_id = ? AND current_price > target_price "
                                     "ORDER BY (current_price - target_price) / current_price LIMIT 5", (u["user_id"],)).fetchall()
                if games:
                    text += "\n\n" + t(lang, "sale_games_head") + "".join(
                        f"\n• {esc(g['game_name'])} — {format_price(g['current_price'], region)} ({t(lang, 'goal_short')} {format_price(g['target_price'], region)})" for g in games)
                await safe_send(u["user_id"], text)
                await asyncio.sleep(0.05)
        conn.close()
    except Exception as e:
        log.exception("check_sales error")
        await alert_admins(f"check_sales: {e}")

# ======================================================================
#                              СРАВНЕНИЕ РЕГИОНОВ
# ======================================================================
async def build_regions_response(lang: str, app_id: str, name_hint: str = ""):
    data = await svc.compare_regions(app_id)
    if not data:
        return t(lang, "reg_notfound"), None
    avail = [d for d in data if d["available"]]
    if not avail:
        return t(lang, "reg_notfound"), None
    game_name = name_hint or avail[0]["name"] or app_id
    lines = [t(lang, "reg_head", name=esc(game_name))]
    best = min(avail, key=lambda x: x["usd"])
    for d in data:
        if not d["available"]:
            lines.append(f"{region_name(d['region'], lang)}: {t(lang, 'reg_unavail')}")
        else:
            mark = " ✅" if d is best and len(avail) > 1 else ""
            lines.append(f"{region_name(d['region'], lang)}: {format_price(d['price'], d['region'])} (≈ ${d['usd']:.2f}){mark}")
    if len(avail) > 1:
        worst = max(avail, key=lambda x: x["usd"])
        if worst["usd"] > 0 and worst is not best:  
         lines.append(t(lang, "reg_best", region=region_name(best["region"], lang), pct=round((1 - best["usd"] / worst["usd"]) * 100)))
    ru_row = next((d for d in data if d["region"] == "ru"), None)
    kz_row = next((d for d in data if d["region"] == "kz"), None)
    if kz_row and kz_row["available"]:
        if not ru_row or not ru_row["available"]:
            lines.append(t(lang, "gift_kz_blocked"))
        elif ru_row["usd"] > 0:
            diff_pct = round(abs(ru_row["usd"] - kz_row["usd"]) / ru_row["usd"] * 100)
            if kz_row["usd"] < ru_row["usd"] and diff_pct > 10:
                lines.append(t(lang, "gift_kz_diff", pct=diff_pct))
            else:
                lines.append(t(lang, "gift_kz_ok", pct=diff_pct))
    lines.append(t(lang, "reg_note"))      
    lines.append(t(lang, "reg_note"))
    photo = await svc.render_regions_card(app_id, game_name, data)
    return "\n".join(lines), photo

@dp.message(Command("regions"))
async def regions_cmd(message: Message, command: CommandObject):
    lang, region = user_ctx(message)
    if not command.args:
        await message.answer(t(lang, "reg_usage"), parse_mode="HTML")
        return
    found = await svc.find_steam_app(command.args, region)
    if not found:
        await message.answer(t(lang, "reg_notfound"))
        return
    text, photo = await build_regions_response(lang, found["app_id"], found["name"])
    await safe_send(message.chat.id, text, photo=photo)

@dp.callback_query(F.data.startswith("reg:"))
async def regions_callback(callback: CallbackQuery):
    lang = get_user(callback.from_user.id)["lang"] or "ru"
    await callback.answer()
    text, photo = await build_regions_response(lang, callback.data.split(":", 1)[1])
    await safe_send(callback.message.chat.id, text, photo=photo)

# ======================================================================
#                              INLINE
# ======================================================================
@dp.inline_query()
async def inline_handler(q: InlineQuery):
    lang = guess_lang(q.from_user)
    text = (q.query or "").strip()
    if len(text) < 2:
        await q.answer([], cache_time=5, switch_pm_text=t(lang, "inline_hint"), switch_pm_parameter="inline")
        return
    conn = get_conn()
    row = conn.execute("SELECT region, lang FROM users WHERE user_id = ?", (q.from_user.id,)).fetchone()
    conn.close()
    region = (row["region"] if row else None) or "by"
    lang = (row["lang"] if row else None) or lang
    try:
        found = await asyncio.wait_for(svc.inline_search(text, region), timeout=7)
    except asyncio.TimeoutError:
        found = []
    articles = []
    for r in found:
        price = format_price(r["final"], region)
        old = f" ({t(lang, 'was')} {format_price(r['initial'], region)}, −{r['discount']}%)" if r["discount"] else ""
        body = f"🎮 {esc(r['name'])}\n{price}{old}\n{a(r['url'], 'Steam')}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text=t(lang, "inline_track"), url=f"https://t.me/{BOT_USERNAME}?start=add_{r['app_id']}_{q.from_user.id}")]])
        articles.append(InlineQueryResultArticle(
            id=r["app_id"], title=r["name"], description=price + old, thumbnail_url=steam_header_url(r["app_id"]),
            input_message_content=InputTextMessageContent(message_text=body, parse_mode="HTML", disable_web_page_preview=True),
            reply_markup=kb))
    await q.answer(articles, cache_time=60, is_personal=True)

# ======================================================================
#                              РЕФЕРАЛКА (экран)
# ======================================================================
@dp.message(Command("ref"))
@dp.message(menu_filter("ref"))
async def referral_cmd(message: Message):
    uid = message.from_user.id
    u = get_user(uid)
    lang = u["lang"] or "ru"
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{uid}"
    conn = get_conn()
    reg = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ?", (uid,)).fetchone()["c"]
    active = conn.execute("SELECT COUNT(*) AS c FROM referrals WHERE referrer_id = ? AND rewarded = 1", (uid,)).fetchone()["c"]
    conn.close()
    tier = get_tier(u)
    status = (t(lang, "ref_status_tier", label=t(lang, "tier_" + tier)) if tier != "free"
              else t(lang, "ref_status_slots", bonus=u["bonus_slots"] or 0, slots=max_slots(u)))
    reward = t(lang, "reward_forever") if REF_PREMIUM_DAYS == 0 else t(lang, "reward_days", days=REF_PREMIUM_DAYS)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "ref_share_btn"), url=share_url(t(lang, "ref_share_text"), ref_link))]])
    await message.answer(t(lang, "ref_text", need=REF_FRIENDS_FOR_PREMIUM, reward=reward, reg=reg, active=active, status=status, link=ref_link),
                         parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)

# ======================================================================
#                              НАСТРОЙКИ
# ======================================================================
@dp.message(Command("store"))
@dp.message(menu_filter("store"))
async def store_cmd(message: Message):
    u = get_user(message.from_user.id)
    lang, region = u["lang"] or "ru", u["region"] or "by"
    mode = t(lang, "mode_steam" if u["only_steam"] else "mode_all")
    await message.answer(t(lang, "settings_text", mode=mode, region=region_name(region, lang)), parse_mode="HTML", reply_markup=settings_kb(u))

async def refresh_settings_kb(callback: CallbackQuery):
    try:
        await callback.message.edit_reply_markup(reply_markup=settings_kb(get_user(callback.from_user.id)))
    except TelegramBadRequest:
        pass

@dp.callback_query(F.data == "toggle_store")
async def toggle_store_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    new = 0 if u["only_steam"] else 1
    set_user_field(u["user_id"], "only_steam", new)
    await callback.answer(t(u["lang"] or "ru", "toast_store_steam" if new else "toast_store_all"))
    await refresh_settings_kb(callback)

@dp.callback_query(F.data == "cycle_region")
async def cycle_region_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    order = ["by", "ru", "kz", "ua"]
    cur = u["region"] or "by"
    new = order[(order.index(cur) + 1) % len(order)] if cur in order else "by"
    set_user_field(u["user_id"], "region", new)
    await callback.answer(t(u["lang"] or "ru", "toast_region", name=region_name(new, u["lang"] or "ru")))
    await refresh_settings_kb(callback)

TOGGLES = {"toggle_free": "notify_free", "toggle_digest": "notify_digest", "toggle_sales": "notify_sales"}

@dp.callback_query(F.data.in_(set(TOGGLES)))
async def generic_toggle(callback: CallbackQuery):
    field = TOGGLES[callback.data]
    u = get_user(callback.from_user.id)
    new = 0 if (1 if u[field] is None else u[field]) else 1
    set_user_field(u["user_id"], field, new)
    await callback.answer(t(u["lang"] or "ru", f"toast_{field.split('_')[1]}_{'on' if new else 'off'}"))
    await refresh_settings_kb(callback)

@dp.callback_query(F.data == "toggle_lang")
async def toggle_lang_callback(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    new = "en" if (u["lang"] or "ru") == "ru" else "ru"
    set_user_field(u["user_id"], "lang", new)
    await callback.answer(t(new, "toast_lang"))
    await refresh_settings_kb(callback)
    await callback.message.answer(t(new, "lang_changed"), reply_markup=get_main_menu(new))

# ======================================================================
#                              ГРУППЫ
# ======================================================================
@dp.message(Command("subscribe"))
async def group_subscribe(message: Message):
    lang = guess_lang(message.from_user)
    if is_private(message):
        await message.answer(t(lang, "grp_only_groups"))
        return
    member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    if member.status not in ("creator", "administrator"):
        await message.answer(t(lang, "grp_admin_only"))
        return
    conn = get_conn()
    conn.execute("INSERT INTO chats (chat_id, title, lang, notify) VALUES (?, ?, ?, 1) "
                 "ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title, lang = excluded.lang, notify = 1",
                 (message.chat.id, message.chat.title or "", lang))
    conn.commit()
    conn.close()
    await message.answer(t(lang, "grp_sub_ok"))

@dp.message(Command("unsubscribe"))
async def group_unsubscribe(message: Message):
    lang = guess_lang(message.from_user)
    if is_private(message):
        await message.answer(t(lang, "grp_only_groups"))
        return
    member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    if member.status not in ("creator", "administrator"):
        await message.answer(t(lang, "grp_admin_only"))
        return
    conn = get_conn()
    conn.execute("DELETE FROM chats WHERE chat_id = ?", (message.chat.id,))
    conn.commit()
    conn.close()
    await message.answer(t(lang, "grp_unsub_ok"))

# ======================================================================
#                              ПРЕМИУМ / ОПЛАТА
# ======================================================================
@dp.message(Command("buy"))
@dp.message(Command("premium"))
@dp.message(menu_filter("premium"))
async def premium_cmd(message: Message):
    uid = message.from_user.id
    u = get_user(uid)
    lang, tier = u["lang"] or "ru", get_tier(u)
    is_sub = await is_channel_sub(uid)
    conn = get_conn()
    used = conn.execute("SELECT COUNT(*) AS c FROM tracked_games WHERE user_id = ?", (uid,)).fetchone()["c"]
    conn.close()
    if tier == "pro":
        status = t(lang, "status_pro", date=fmt_date(u["pro_until"]))
    elif tier == "premium":
        status = t(lang, "status_premium_forever") if u["is_premium"] else t(lang, "status_premium_until", date=fmt_date(u["premium_until"]))
    else:
        status = t(lang, "status_free")
    text = t(lang, "prem_text", status=status, used=used, slots="∞" if tier == "pro" else max_slots(u, is_sub=is_sub),
             free_slots=FREE_SLOTS, free_h=FREE_CHECK_SECONDS // 3600, prem=PLANS["prem_30"]["stars"],
             pro=PLANS["pro_30"]["stars"], mins=PRO_CHECK_SECONDS // 60, pct=int(SMART_DROP * 100))
    text += t(lang, "prem_disclaimer")
    await message.answer(text, parse_mode="HTML", reply_markup=plans_kb(lang, ref_eligible(uid), await get_sub_link()))

@dp.callback_query(F.data.startswith("buy:"))
async def buy_callback(callback: CallbackQuery):
    key = callback.data.split(":", 1)[1]
    plan = PLANS.get(key)
    lang = get_user(callback.from_user.id)["lang"] or "ru"
    if not plan or (plan.get("ref_only") and not ref_eligible(callback.from_user.id)):
        await callback.answer(t(lang, "precheckout_bad"), show_alert=True)
        return
    await callback.answer()
    await bot.send_invoice(chat_id=callback.from_user.id, title=plan["title"], description=plan["desc"], payload=key,
                           provider_token="", currency="XTR", prices=[LabeledPrice(label=plan["title"], amount=plan["stars"])])

@dp.pre_checkout_query()
async def process_pre_checkout_query(q: PreCheckoutQuery):
    plan = PLANS.get(q.invoice_payload)
    if plan and not (plan.get("ref_only") and not ref_eligible(q.from_user.id)):
        await bot.answer_pre_checkout_query(q.id, ok=True)
    else:
        await bot.answer_pre_checkout_query(q.id, ok=False, error_message="Тариф недоступен / Plan unavailable")

@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    sp, uid = message.successful_payment, message.from_user.id
    plan = PLANS.get(sp.invoice_payload)
    lang = get_user(uid)["lang"] or "ru"
    conn = get_conn()
    conn.execute("INSERT INTO payments (user_id, payload, stars, charge_id, ts) VALUES (?, ?, ?, ?, ?)",
                 (uid, sp.invoice_payload, sp.total_amount, sp.telegram_payment_charge_id, time.time()))
    reply = t(lang, "paid_ok")
    if plan and plan["kind"] == "premium":
        cur = conn.execute("SELECT COALESCE(premium_until, 0) AS p FROM users WHERE user_id = ?", (uid,)).fetchone()["p"]
        new_until = max(time.time(), cur) + plan.get("days", 30) * 86400
        conn.execute("UPDATE users SET premium_until = ? WHERE user_id = ?", (new_until, uid))
        reply += "\n" + t(lang, "paid_premium", date=fmt_date(new_until))
    elif plan and plan["kind"] == "pro":
        cur = conn.execute("SELECT COALESCE(pro_until, 0) AS p FROM users WHERE user_id = ?", (uid,)).fetchone()["p"]
        exp = getattr(sp, "subscription_expiration_date", None)
        new_until = max(cur, float(exp)) if exp else max(time.time(), cur) + plan["days"] * 86400
        conn.execute("UPDATE users SET pro_until = ? WHERE user_id = ?", (new_until, uid))
        reply += "\n" + t(lang, "paid_pro", date=fmt_date(new_until), mins=PRO_CHECK_SECONDS // 60)
    else:
        reply += "\n" + t(lang, "paid_donate")
    conn.commit()
    conn.close()
    await message.answer(reply, parse_mode="HTML", reply_markup=get_main_menu(lang))
    for admin in ADMIN_IDS:
        await safe_send(admin, f"💰 user {uid}, {sp.invoice_payload}, {sp.total_amount} ⭐\ncharge: {sp.telegram_payment_charge_id}")

# ======================================================================
#                              АДМИН-КОМАНДЫ
# ======================================================================
@dp.message(Command("stats"), F.from_user.id.in_(ADMIN_IDS))
async def admin_stats(message: Message):
    conn = get_conn()
    now = time.time()
    q = lambda sql, p=(): conn.execute(sql, p).fetchone()[0]
    text = (
        "📊 Статистика\n"
        f"Пользователей: {q('SELECT COUNT(*) FROM users')} (EN: {q('SELECT COUNT(*) FROM users WHERE lang = ?', ('en',))})\n"
        f"Premium: {q('SELECT COUNT(*) FROM users WHERE is_premium = 1 OR COALESCE(premium_until,0) > ?', (now,))}\n"
        f"Pro: {q('SELECT COUNT(*) FROM users WHERE COALESCE(pro_until,0) > ?', (now,))}\n"
        f"Игр в слежении: {q('SELECT COUNT(*) FROM tracked_games')}\n"
        f"Групп-подписчиков: {q('SELECT COUNT(*) FROM chats')}\n"
        f"Платежей: {q('SELECT COUNT(*) FROM payments')} на {q('SELECT COALESCE(SUM(stars),0) FROM payments')} ⭐\n"
        f"Активных рефералов: {q('SELECT COUNT(*) FROM referrals WHERE rewarded = 1')}\n"
        f"Спонсор: {meta_get('sponsor') or '—'}"
    )
    conn.close()
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("broadcast"), F.from_user.id.in_(ADMIN_IDS))
async def admin_broadcast(message: Message, command: CommandObject):
    if not command.args:
        await message.answer("/broadcast текст (HTML разрешён)")
        return
    rows = recipients()
    await message.answer(f"Рассылаю {len(rows)} пользователям...")
    sent = 0
    for r in rows:
        sent += 1 if await safe_send(r["id"], command.args) else 0
        await asyncio.sleep(0.05)
    await message.answer(f"✅ Доставлено: {sent}/{len(rows)}")

@dp.message(Command("post_top"), F.from_user.id.in_(ADMIN_IDS))
async def cmd_post_top(message: Message):
    if not CHANNEL_ID:
        await message.answer("⚠️ Переменная CHANNEL_ID не задана в настройках Render!")
        return
    await message.answer(f"⏳ Публикую топ скидок в {CHANNEL_ID}...")
    await channel_top_deals()
    await message.answer(f"✅ Готово! Проверь канал {CHANNEL_ID}")

@dp.message(Command("test_digest"), F.from_user.id.in_(ADMIN_IDS))
async def cmd_test_digest(message: Message):
    await message.answer("⏳ Запускаю рассылку пятничного дайджеста...")
    await weekly_digest()
    await message.answer("✅ Дайджест разослан!")

@dp.message(Command("sponsor"), F.from_user.id.in_(ADMIN_IDS))
async def admin_sponsor(message: Message, command: CommandObject):
    if not command.args:
        await message.answer(f"Сейчас: {meta_get('sponsor') or '—'}\n/sponsor текст (HTML) или /sponsor off")
        return
    meta_set("sponsor", None if command.args.strip().lower() == "off" else command.args.strip())
    await message.answer("✅ Готово")

@dp.message(Command("addsale"), F.from_user.id.in_(ADMIN_IDS))
async def admin_addsale(message: Message, command: CommandObject):
    m = re.match(r"(\d{4}-\d{2}-\d{2})\s+(\d{4}-\d{2}-\d{2})\s+(.+)", command.args or "")
    if not m:
        await message.answer("/addsale 2027-11-25 2027-12-02 Название распродажи")
        return
    conn = get_conn()
    conn.execute("INSERT INTO sales (name, start, end) VALUES (?, ?, ?)", (m.group(3), m.group(1), m.group(2)))
    conn.commit()
    conn.close()
    await message.answer("✅ Событие добавлено в календарь")

@dp.message(Command("grant"), F.from_user.id.in_(ADMIN_IDS))
async def admin_grant(message: Message, command: CommandObject):
    try:
        uid_s, days_s = (command.args or "").split()
        uid, days = int(uid_s), int(days_s)
    except ValueError:
        await message.answer("/grant user_id дни (0 = сбросить до Free)")
        return
    get_user(uid)
    conn = get_conn()
    if days <= 0:
        conn.execute("UPDATE users SET pro_until = 0, premium_until = 0, is_premium = 0 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        await message.answer(f"✅ Тариф пользователя {uid} сброшен до Free.")
        return
    cur = conn.execute("SELECT COALESCE(pro_until, 0) AS p FROM users WHERE user_id = ?", (uid,)).fetchone()["p"]
    conn.execute("UPDATE users SET pro_until = ? WHERE user_id = ?", (max(time.time(), cur) + days * 86400, uid))
    conn.commit()
    conn.close()
    await message.answer(f"✅ Pro выдан {uid} на {days} дн.")
    await safe_send(uid, t(get_user(uid)["lang"] or "ru", "granted", days=days))

@dp.message(Command("refund"), F.from_user.id.in_(ADMIN_IDS))
async def admin_refund(message: Message, command: CommandObject):
    try:
        uid_s, charge_id = (command.args or "").split()
        await bot.refund_star_payment(user_id=int(uid_s), telegram_payment_charge_id=charge_id)
        await message.answer("✅ Возврат Stars выполнен (тариф при необходимости снимите вручную).")
    except Exception as e:
        await message.answer(f"❌ {e}\n/refund user_id charge_id")

@dp.message(Command("backup"), F.from_user.id.in_(ADMIN_IDS))
async def admin_backup(message: Message):
    path = await asyncio.to_thread(backup_db)
    await message.answer_document(FSInputFile(path), caption="💾 Бэкап БД")

async def daily_backup():
    try:
        path = await asyncio.to_thread(backup_db)
        log.info("Бэкап БД: %s", path)
    except Exception as e:
        log.exception("backup error")
        await alert_admins(f"backup: {e}")

@dp.errors()
async def on_error(event: ErrorEvent):
    log.exception("Необработанная ошибка", exc_info=event.exception)
    await alert_admins(f"{type(event.exception).__name__}: {event.exception}")
    return True

# ======================================================================
#                              ЗАПУСК
# ======================================================================
async def handle_root(request):
    return web.Response(text="Bot is alive!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_root)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080))).start()

async def main():
    global BOT_USERNAME
    init_db()
    await start_web_server()
    BOT_USERNAME = (await bot.get_me()).username
    for lang, code in (("ru", None), ("en", "en")):
        cmds = [BotCommand(command=c, description=t(lang, "cmd_" + c)) for c in
                ("start", "add", "list", "top", "free", "regions", "quiz", "premium", "ref", "support", "terms")]
        await bot.set_my_commands(cmds, language_code=code)
    
    sch = AsyncIOScheduler(timezone="UTC")
    opts = dict(max_instances=1, coalesce=True)
    sch.add_job(check_prices, "interval", seconds=FREE_CHECK_SECONDS, kwargs={"mode": "regular"}, **opts)
    sch.add_job(check_prices, "interval", seconds=PREMIUM_CHECK_SECONDS, kwargs={"mode": "premium"}, **opts)
    sch.add_job(check_prices, "interval", seconds=PRO_CHECK_SECONDS, kwargs={"mode": "pro"}, **opts)
    sch.add_job(check_freebies, "interval", seconds=1800, **opts)
    sch.add_job(weekly_digest, "cron", day_of_week="fri", hour=15, minute=0, **opts)       # пятница 18:00 МСК
    sch.add_job(check_sales, "cron", hour=9, minute=5, **opts)
    sch.add_job(sync_wishlists, "cron", hour=3, minute=0, **opts)
    sch.add_job(channel_top_deals, "cron", hour=10, minute=0, **opts)
    sch.add_job(daily_backup, "cron", hour=2, minute=0, **opts)
    sch.start()
    
    asyncio.create_task(check_freebies())
    log.info("Бот @%s запущен", BOT_USERNAME)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())

if __name__ == "__main__":
    asyncio.run(main())
