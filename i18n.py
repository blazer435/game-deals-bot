"""Тексты интерфейса бота (RU / EN) и кнопки главного меню."""

STRINGS = {
    "ru": {
        # Главное меню (кнопки)
        "menu_add": "➕ Добавить игру",
        "menu_list": "📋 Мои игры",
        "menu_top": "🔥 Топ скидок",
        "menu_free": "🎁 Раздачи",
        "menu_wish": "📥 Вишлист Steam",
        "menu_ref": "👥 Друзья и бонусы",
        "menu_store": "⚙️ Настройки",
        "menu_premium": "⭐ Premium / Pro",
        "menu_support": "🆘 Поддержка",

        # Команды (меню Telegram)
        "cmd_start": "Запустить бота",
        "cmd_add": "Добавить игру в слежение",
        "cmd_list": "Список отслеживаемых игр",
        "cmd_top": "Топ скидок прямо сейчас",
        "cmd_free": "Бесплатные раздачи игр",
        "cmd_regions": "Сравнить цены по регионам Steam",
        "cmd_premium": "Тарифы Premium и Pro",
        "cmd_ref": "Пригласить друзей",
        "cmd_support": "Написать в поддержку",

        # Старт и группы
        "start_text": (
            "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
            "Я слежу за ценами в Steam, Epic Games, GOG и других магазинах, "
            "чтобы ты покупал игры по самой низкой цене.\n\n"
            "• Нажми <b>«➕ Добавить игру»</b> или напиши <code>/add Ведьмак 3 10</code>\n"
            "• Импортируй весь свой <b>Вишлист Steam</b> в один клик\n"
            "• Получай уведомления о <b>бесплатных раздачах</b>"
        ),
        "settings_hint": "⚙️ Быстрые настройки поиска и уведомлений:",
        "group_start": (
            "Привет! Я слежу за скидками и раздачами игр 🎮\n"
            "Админ чата может подписать группу на бесплатные раздачи командой <code>/subscribe</code>."
        ),
        "grp_only_groups": "Эта команда работает только в групповых чатах.",
        "grp_admin_only": "Только администратор группы может менять подписку.",
        "grp_sub_ok": "✅ Группа подписана на уведомления о бесплатных раздачах игр!",
        "grp_unsub_ok": "❌ Подписка группы на раздачи отключена.",

        # Настройки
        "settings_text": "⚙️ <b>Настройки</b>\n\nРежим поиска: <b>{mode}</b>\nРегион цен: <b>{region}</b>",
        "mode_steam": "Только Steam",
        "mode_all": "Все магазины",
        "btn_store_steam": "🎮 Магазины: Только Steam",
        "btn_store_all": "🌐 Магазины: Все (Steam, Epic, GOG...)",
        "btn_region": "🌍 Регион: {name}",
        "btn_free_on": "🎁 Раздачи: Вкл",
        "btn_free_off": "🎁 Раздачи: Выкл",
        "btn_digest_on": "📰 Сводка недели: Вкл",
        "btn_digest_off": "📰 Сводка недели: Выкл",
        "btn_sales_on": "📅 Напоминания о распродажах: Вкл",
        "btn_sales_off": "📅 Напоминания о распродажах: Выкл",
        "btn_lang": "🗣 Язык: Русский (Switch to EN)",
        "toast_store_steam": "Теперь ищу только в Steam",
        "toast_store_all": "Теперь ищу во всех магазинах",
        "toast_region": "Регион изменён: {name}",
        "toast_free_on": "Уведомления о раздачах включены",
        "toast_free_off": "Уведомления о раздачах выключены",
        "toast_digest_on": "Еженедельная сводка включена",
        "toast_digest_off": "Еженедельная сводка выключена",
        "toast_sales_on": "Напоминания о распродажах включены",
        "toast_sales_off": "Напоминания о распродажах выключены",
        "toast_lang": "Language switched to English",
        "lang_changed": "✅ Язык интерфейса: Русский",

        # Добавление игры
        "add_prompt": "🎮 Введи <b>название игры</b> (можно по-русски или сленгом, например: <i>Ведьмак 3</i>, <i>ГТА 5</i>, <i>Rust</i>):",
        "cancel_btn": "❌ Отмена",
        "cancelled": "Действие отменено.",
        "send_text": "Пожалуйста, отправь название текстом.",
        "add_interrupted": "Добавление игры прервано.",
        "price_prompt": "💰 Игра: <b>{title}</b>\nВведи желаемую цену в <b>{symbol}</b> (например: <code>{example}</code>):",
        "bad_price": "❌ Введи корректную цену числом (например: <code>15</code> или <code>499</code>).",
        "add_usage": "Формат: <code>/add Название_игры Желаемая_цена</code>\nПример: <code>/add Cyberpunk 2077 15</code>",
        "searching": "🔎 Ищу <b>{title}</b>...",
        "hint_only_steam": "\n💡 У тебя включён фильтр <b>Только Steam</b> — попробуй переключить на все магазины в /store.",
        "hint_region": "\n💡 Для регионов РФ/КЗ проверяется только каталог Steam.",
        "not_found": "😕 Игра не найдена или недоступна в выбранном регионе.{hint}",
        "updated": "🔄 Обновлено!\nИгра: <b>{title}</b>\nНовая цель: <b>{target}</b> (сейчас: {price} в {store})",
        "slots_full": (
            "🚫 Заняты все слоты: <b>{count}/{limit}</b>.\n\n"
            "Удали лишнюю игру в <b>«📋 Мои игры»</b>, пригласи друзей за бонусные слоты или оформи <b>Premium / Pro</b>!"
        ),
        "hist_note": "\n📉 Исторический минимум: <b>{low}</b>",
        "hist_note_wait": " (твоя цель ниже рекорда — возможно, придётся подождать)",
        "verdict_best": "🔥 <b>Вердикт:</b> минимальная цена за всё время, надо брать!",
        "verdict_good": "👍 <b>Вердикт:</b> отличная скидка, близко к рекорду.",
        "verdict_wait": "⏳ <b>Вердикт:</b> бывало и дешевле, лучше подождать скидку.",
        "cheaper_now": (
            "🔥 <b>Отличная новость!</b>\n"
            "Игра <b>{title}</b> уже стоит <b>{price}</b> ({store}) — это ниже твоей цели ({target})!{note}\n\n"
            "👉 {link}"
        ),
        "added": (
            "✅ <b>Добавлено в отслеживание!</b>\n"
            "Игра: <b>{title}</b>\n"
            "Сейчас: <b>{price}</b> ({store})\n"
            "Твоя цель: <b>{target}</b>{note}"
        ),
        "open_store": "Открыть в магазине",
        "upsell_pro": "💡 <i>На тарифе Pro цены проверяются каждые 15 минут + приходят умные алерты о резких обвалах цен.</i>",
        "trial_granted": (
            "🎁 <b>Подарок за первую игру!</b>\n"
            "Мы активировали тебе бесплатный <b>Pro на {days} дн.</b> — проверка цен каждые {mins} мин. и умные уведомления о скидках!"
        ),
        "qadd_fail": "Не удалось получить цену этой игры в выбранном регионе.",
        "qadd_toast": "Добавляю игру в отслеживание...",
        "btn_regions": "🌍 Сравнить цены в РФ / КЗ / СНГ",
        "btn_share_game": "📤 Поделиться с другом",
        "share_game_text": "Смотри, {name} сейчас стоит {price}! Отслеживаю скидки в этом боте:",

        # Список игр
        "list_head": "📋 <b>Твои игры ({n})</b> · Стр. {page}/{pages}\n\n",
        "shop": "Магазин",
        "list_goal": "Цель: <b>{target}</b> · Сейчас: <b>{cur}</b>",
        "btn_refresh": "🔄 Обновить цены сейчас",
        "btn_delete": "🗑 {name}",
        "list_empty": "У тебя пока нет отслеживаемых игр. Нажми «➕ Добавить игру»!",
        "list_empty_after": "Список отслеживания пуст.",
        "game_deleted": "Игра удалена",
        "list_wait": "Подожди ещё {sec} сек. перед следующим обновлением.",
        "list_updating": "Обновляю цены...",
        "list_updated": "\n✅ <i>Обновлено игр: {n}</i>",

        # Уведомления о скидках
        "reason_hist": "Цена упала до <b>исторического минимума</b> — <b>{price}</b>!",
        "reason_target": "Цена достигла твоей цели: <b>{price}</b> (цель: {target})!",
        "reason_drop": "Цена резко упала на <b>−{pct}%</b> — теперь <b>{price}</b>!",
        "alert_text": "🔥 <b>СКИДКА!</b>\n\n🎮 <b>{title}</b>\n🏪 Магазин: <b>{store}</b>\n{reason}\n\n👉 {link}",
        "alert_link": "Забрать по скидке",
        "alert_upsell": "⚡ <i>Хочешь узнавать о скидках каждые 15 минут? Подключи Pro в разделе «⭐ Premium / Pro».</i>",
        "alert_share_btn": "📢 Рассказать друзьям",
        "alert_share_text": "🔥 Скидка на {title} — всего {price} в {store}!",

        # Вишлист Steam
        "wish_prompt": (
            "📥 <b>Импорт вишлиста Steam</b>\n\n"
            "Отправь ссылку на свой профиль Steam (например: <code>https://steamcommunity.com/id/твой_ник</code> или SteamID64).\n"
            "<i>Важно: в настройках приватности Steam «Детали игр» должны быть открыты для всех.</i>"
        ),
        "import_interrupted": "Импорт вишлиста отменён.",
        "wish_slots_full": "🚫 У тебя заняты все слоты ({count}/{limit}). Освободи место или расширь лимит в /premium.",
        "wish_loading": "⏳ Загружаю вишлист Steam и проверяю цены...",
        "wish_err_profile": "Не удалось найти профиль Steam. Проверь ссылку или ник.",
        "wish_err_private": "Вишлист скрыт настройками приватности Steam. Открой доступ к списку желаемого в настройках профиля.",
        "wish_err_empty": "В твоём вишлисте Steam пока пусто.",
        "wish_all_added": "Все доступные игры из твоего вишлиста уже отслеживаются!",
        "wish_nothing": "Не удалось добавить игры (возможно, они бесплатные или ещё не вышли).",
        "wish_done_head": "✅ <b>Импортировано игр: {n}</b> (цель поставлена на −20% от текущей цены):\n\n",
        "wish_more": "<i>...и ещё {n} игр</i>\n",
        "wish_skipped": "Пропущено бесплатных/невышедших игр: {n}",
        "wish_left": "🔒 Осталось ещё {n} игр в вишлисте — сними лимит в /premium!",
        "wish_autosync_hint": "💡 <i>На тарифе Pro новые игры из твоего вишлиста Steam добавляются автоматически каждый день.</i>",
        "sync_added": "🔄 <b>Автосинхронизация вишлиста Steam</b>\nДобавлено новых игр: <b>{n}</b>\n\n{names}",

        # Топ скидок
        "top_loading": "🔥 Собираю лучшие скидки в регионе...",
        "top_fail": "Не удалось загрузить топ скидок. Попробуй чуть позже.",
        "top_head": "🔥 <b>Топ скидок прямо сейчас ({region})</b>\n\n",
        "top_item": "• <b>{title}</b> (−{disc}%)\n   <b>{price}</b> <s>{old}</s> · {link}\n\n",
        "open": "Steam",
        "top_foot": "👇 Нажми на игру ниже, чтобы начать отслеживать её цену:",
        "btn_track": "➕ {title}",

        # Раздачи
        "free_loading": "🎁 Проверяю актуальные раздачи...",
        "free_none": "Сейчас активных бесплатных раздач не найдено.",
        "free_head": "🎁 <b>Бесплатные раздачи игр прямо сейчас:</b>\n\n",
        "freebie_new": "🎁 <b>Новая бесплатная раздача!</b>\n\n",
        "freebie_worth": " (обычно {worth})",
        "freebie_store": "Платформа",
        "freebie_until": "⏰ До: {end}",
        "freebie_take": "Забрать бесплатно",

        # Сводка недели и распродажи
        "digest_head": "📰 <b>Еженедельная игровая сводка</b>",
        "digest_drops": "📉 <b>Подешевели за неделю из твоего списка:</b>",
        "digest_near": "🎯 <b>Ближе всего к твоей цели:</b>",
        "digest_near_item": "{name}: сейчас {cur} (цель {target})",
        "digest_nogames": "Добавь игры в отслеживание, чтобы видеть здесь динамику цен!",
        "digest_top": "🔥 <b>Лучшие скидки недели:</b>",
        "digest_free": "🎁 <b>Всё ещё можно забрать бесплатно:</b>",
        "digest_foot": "Управлять рассылками можно в /store.",
        "ad_label": "Партнёрский блок",
        "sale_soon": "📅 <b>Через {days} дн. ({date}) стартует {name}!</b>",
        "sale_start": "🎉 <b>Сегодня стартовала {name}!</b> Продлится до {end}.",
        "sale_games_head": "Проверь игры из твоего списка:",
        "goal_short": "цель",

        # Сравнение регионов
        "reg_usage": "Введи название игры: <code>/regions Cyberpunk 2077</code>",
        "reg_notfound": "Не удалось найти игру или цены по регионам.",
        "reg_head": "🌍 <b>Сравнение цен в Steam: {name}</b>\n",
        "reg_best": "\n💡 Выгоднее всего в <b>{region}</b> (дешевле на <b>{pct}%</b>).",
        "reg_note": "\n<i>Цены переведены в $ по текущему курсу для наглядности.</i>",

        # Inline-режим
        "inline_hint": "Введи название игры для поиска...",
        "was": "было",
        "inline_track": "🔔 Отслеживать скидку",

        # Рефералка
        "ref_notify_new": "👤 По твоей ссылке перешёл новый пользователь! Бонус начислится, как только он добавит первую игру.",
        "ref_notify_active": "🎉 Твой друг добавил первую игру! Тебе начислен <b>+1 слот</b> ({active}/{need} до Premium).",
        "ref_bonus_me": "🎁 Ты перешёл по приглашению друга и получил <b>+1 бонусный слот</b> для игр!",
        "ref_premium_forever": "🏆 <b>Поздравляем!</b> Ты пригласил достаточно друзей и получил <b>Premium навсегда</b>!",
        "ref_premium_days": "🏆 <b>Поздравляем!</b> За приглашение {need} друзей тебе начислен <b>Premium на {days} дн.</b>!",
        "ref_status_tier": "Твой статус: <b>{label}</b> (безлимит слотов)",
        "ref_status_slots": "Бонусных слотов: <b>+{bonus}</b> (всего доступно: <b>{slots}</b>)",
        "reward_forever": "Premium навсегда",
        "reward_days": "Premium на {days} дн.",
        "ref_share_btn": "📤 Пригласить друга",
        "ref_share_text": "Лови крутого бота, который сам следит за скидками на игры в Steam и присылает раздачи:",
        "ref_text": (
            "👥 <b>Реферальная программа</b>\n\n"
            "• За каждого друга, который добавит хотя бы 1 игру, вы оба получаете <b>+1 слот</b>.\n"
            "• Пригласи <b>{need} друзей</b> и получи <b>{reward}</b> бесплатно!\n\n"
            "Перешли по ссылке: <b>{reg}</b> · Активных: <b>{active}/{need}</b>\n"
            "{status}\n\n"
            "🔗 Твоя ссылка:\n<code>{link}</code>"
        ),

        # Тарифы и оплата
        "tier_free": "Free",
        "tier_premium": "Premium",
        "tier_pro": "PRO 🚀",
        "status_free": "Free (базовый)",
        "status_premium_forever": "Premium навсегда ⭐",
        "status_premium_until": "Premium до {date} ⭐",
        "status_pro": "PRO до {date} 🚀",
        "prem_text": (
            "⭐ <b>Тарифы и возможности</b>\n\n"
            "Текущий статус: <b>{status}</b>\n"
            "Использовано слотов: <b>{used} / {slots}</b>\n\n"
            "🆓 <b>Free:</b> до {free_slots} игр, проверка раз в {free_h} ч.\n"
            "⭐ <b>Premium ({prem} ⭐ навсегда):</b> безлимит игр, полный импорт вишлиста, без рекламы.\n"
            "🚀 <b>Pro (от {pro} ⭐ / 30 дн.):</b> проверка каждые <b>{mins} мин.</b>, умные уведомления при обвале цены на {pct}%+, ежедневная автосинхронизация вишлиста Steam и приоритет в поддержке."
        ),
        "btn_plan_premium": "⭐ Premium навсегда — {stars} ⭐",
        "btn_plan_pro30": "🚀 Pro на 30 дней — {stars} ⭐",
        "btn_plan_pro365": "🚀 Pro на год — {stars} ⭐",
        "btn_plan_proref": "🎁 Pro 30 дн. (скидка друга) — {stars} ⭐",
        "btn_plan_sub": "🔄 Pro подписка (автопродление) — {stars} ⭐",
        "btn_donate": "☕ {stars} ⭐",
        "precheckout_bad": "Этот тариф сейчас недоступен.",
        "paid_ok": "🎉 <b>Оплата прошла успешно!</b>",
        "paid_premium": "Тебе активирован <b>Premium навсегда</b> — все лимиты сняты!",
        "paid_pro": "Тебе активирован <b>PRO до {date}</b> (проверка цен каждые {mins} мин.)!",
        "paid_donate": "Спасибо за поддержку развития бота! ❤️",
        "granted": "🎁 Администратор выдал тебе <b>PRO-доступ на {days} дн.</b>!",

        # Поддержка
        "support_unavailable": "Служба поддержки временно недоступна.",
        "support_prompt": "🆘 Напиши свой вопрос или сообщение одним постом — мы ответим прямо здесь в боте:",
        "support_paynote": "\n<i>Если вопрос по оплате Stars, укажи детали платежа.</i>",
        "support_cancelled": "Обращение в поддержку отменено.",
        "support_wait": "Подожди 30 секунд перед отправкой следующего сообщения.",
        "support_sent": "✅ Сообщение отправлено! Мы ответим тебе прямо в этот чат.",
        "support_fail": "Не удалось отправить сообщение. Попробуй позже.",
        "support_reply_head": "💬 <b>Ответ от поддержки:</b>",
        "support_reply_btn": "↩️ Ответить поддержке",
                "cmd_terms": "Условия сервиса и дисклеймер",
        "terms_text": (
            "ℹ️ <b>О сервисе и условия использования</b>\n\n"
            "• <b>Не является магазином:</b> бот лишь отслеживает открытые цены в Steam, Epic Games, GOG и других площадках. Покупка происходит напрямую на сайтах магазинов.\n"
            "• <b>Актуальность цен:</b> цены, региональная доступность и наличие скидок могут меняться магазинами в любой момент без предупреждения.\n"
            "• <b>Партнёрские ссылки:</b> часть ссылок может содержать партнёрские метки — это помогает развивать проект и не влияет на цену для вас.\n"
            "• <b>Подписки и Stars:</b> доступ к функциям Premium/Pro предоставляется в цифровом виде. По вопросам платежей обращайтесь в /paysupport."
        ),
               "prem_disclaimer": "\n\n💡 <i>Если при покупке Stars в приложении возникает ошибка оплаты — пополните баланс звёзд через официального бота @PremiumBot или веб-версию Telegram.</i>\n\n<i>Оплачивая тариф, вы соглашаетесь с условиями сервиса (/terms). Бот не продаёт игры, а отслеживает цены.</i>",
    },

    "en": {
        "menu_add": "➕ Add Game",
        "menu_list": "📋 My Games",
        "menu_top": "🔥 Top Deals",
        "menu_free": "🎁 Freebies",
        "menu_wish": "📥 Steam Wishlist",
        "menu_ref": "👥 Referrals",
        "menu_store": "⚙️ Settings",
        "menu_premium": "⭐ Premium / Pro",
        "menu_support": "🆘 Support",

        "cmd_start": "Start the bot",
        "cmd_add": "Track a game price",
        "cmd_list": "Your tracked games",
        "cmd_top": "Best deals right now",
        "cmd_free": "Free game giveaways",
        "cmd_regions": "Compare Steam regional prices",
        "cmd_premium": "Premium & Pro plans",
        "cmd_ref": "Invite friends",
        "cmd_support": "Contact support",

        "start_text": (
            "Hi! I'm <b>Catch the Discount</b> 🎮\n\n"
            "I track game prices across Steam, Epic Games, GOG and more so you never overpay.\n\n"
            "• Tap <b>«➕ Add Game»</b> or send <code>/add Cyberpunk 2077 15</code>\n"
            "• Import your entire <b>Steam Wishlist</b> in one click\n"
            "• Get instant alerts for <b>free game giveaways</b>"
        ),
        "settings_hint": "⚙️ Quick search & notification settings:",
        "group_start": (
            "Hi! I track game discounts and giveaways 🎮\n"
            "A group admin can subscribe this chat to freebie alerts using <code>/subscribe</code>."
        ),
        "grp_only_groups": "This command works in group chats only.",
        "grp_admin_only": "Only group admins can manage subscriptions.",
        "grp_sub_ok": "✅ This group is now subscribed to free game giveaways!",
        "grp_unsub_ok": "❌ Group giveaway alerts disabled.",

        "settings_text": "⚙️ <b>Settings</b>\n\nStore mode: <b>{mode}</b>\nPrice region: <b>{region}</b>",
        "mode_steam": "Steam Only",
        "mode_all": "All Stores",
        "btn_store_steam": "🎮 Stores: Steam Only",
        "btn_store_all": "🌐 Stores: All (Steam, Epic, GOG...)",
        "btn_region": "🌍 Region: {name}",
        "btn_free_on": "🎁 Giveaways: ON",
        "btn_free_off": "🎁 Giveaways: OFF",
        "btn_digest_on": "📰 Weekly Digest: ON",
        "btn_digest_off": "📰 Weekly Digest: OFF",
        "btn_sales_on": "📅 Sale Reminders: ON",
        "btn_sales_off": "📅 Sale Reminders: OFF",
        "btn_lang": "🗣 Language: English (Переключить на RU)",
        "toast_store_steam": "Now searching Steam only",
        "toast_store_all": "Now searching all stores",
        "toast_region": "Region changed: {name}",
        "toast_free_on": "Giveaway alerts enabled",
        "toast_free_off": "Giveaway alerts disabled",
        "toast_digest_on": "Weekly digest enabled",
        "toast_digest_off": "Weekly digest disabled",
        "toast_sales_on": "Sale reminders enabled",
        "toast_sales_off": "Sale reminders disabled",
        "toast_lang": "Язык переключён на русский",
        "lang_changed": "✅ Interface language: English",

        "add_prompt": "🎮 Enter the <b>game title</b> (e.g. <i>The Witcher 3</i>, <i>GTA 5</i>, <i>Rust</i>):",
        "cancel_btn": "❌ Cancel",
        "cancelled": "Cancelled.",
        "send_text": "Please send the game name as text.",
        "add_interrupted": "Adding game cancelled.",
        "price_prompt": "💰 Game: <b>{title}</b>\nEnter your target price in <b>{symbol}</b> (e.g. <code>{example}</code>):",
        "bad_price": "❌ Please enter a valid number (e.g. <code>15</code>).",
        "add_usage": "Usage: <code>/add Game_Title Target_Price</code>\nExample: <code>/add Cyberpunk 2077 15</code>",
        "searching": "🔎 Searching for <b>{title}</b>...",
        "hint_only_steam": "\n💡 <b>Steam Only</b> filter is ON — try switching to All Stores in /store.",
        "hint_region": "\n💡 Only Steam catalog is checked for RU/KZ regions.",
        "not_found": "😕 Game not found or unavailable in your region.{hint}",
        "updated": "🔄 Updated!\nGame: <b>{title}</b>\nNew target: <b>{target}</b> (current: {price} on {store})",
        "slots_full": (
            "🚫 All tracking slots are full: <b>{count}/{limit}</b>.\n\n"
            "Remove a game in <b>«📋 My Games»</b>, invite friends for bonus slots, or upgrade to <b>Premium / Pro</b>!"
        ),
        "hist_note": "\n📉 Historical low: <b>{low}</b>",
        "hist_note_wait": " (your target is below the record low — might take a while)",
        "verdict_best": "🔥 <b>Verdict:</b> All-time low price — grab it now!",
        "verdict_good": "👍 <b>Verdict:</b> Great deal, very close to historical low.",
        "verdict_wait": "⏳ <b>Verdict:</b> It has been cheaper before — worth waiting.",
        "cheaper_now": (
            "🔥 <b>Great news!</b>\n"
            "<b>{title}</b> is already <b>{price}</b> ({store}) — below your target ({target})!{note}\n\n"
            "👉 {link}"
        ),
        "added": (
            "✅ <b>Added to watchlist!</b>\n"
            "Game: <b>{title}</b>\n"
            "Current best: <b>{price}</b> ({store})\n"
            "Your target: <b>{target}</b>{note}"
        ),
        "open_store": "Open in Store",
        "upsell_pro": "💡 <i>Pro checks prices every 15 minutes and sends smart alerts on sudden price drops.</i>",
        "trial_granted": (
            "🎁 <b>Welcome Gift!</b>\n"
            "We unlocked a free <b>{days}-day Pro trial</b> for you — price checks every {mins} min & smart drop alerts!"
        ),
        "qadd_fail": "Could not fetch price for this game in your region.",
        "qadd_toast": "Adding to watchlist...",
        "btn_regions": "🌍 Compare Regional Prices",
        "btn_share_game": "📤 Share with a friend",
        "share_game_text": "{name} is currently {price}! Tracking game deals with this bot:",

        "list_head": "📋 <b>Your Games ({n})</b> · Page {page}/{pages}\n\n",
        "shop": "Store",
        "list_goal": "Target: <b>{target}</b> · Current: <b>{cur}</b>",
        "btn_refresh": "🔄 Refresh Prices Now",
        "btn_delete": "🗑 {name}",
        "list_empty": "Your watchlist is empty. Tap «➕ Add Game» to start!",
        "list_empty_after": "Your watchlist is now empty.",
        "game_deleted": "Game removed",
        "list_wait": "Please wait {sec}s before refreshing again.",
        "list_updating": "Updating prices...",
        "list_updated": "\n✅ <i>Updated {n} games</i>",

        "reason_hist": "Dropped to an <b>all-time low</b> — <b>{price}</b>!",
        "reason_target": "Hit your target price: <b>{price}</b> (goal: {target})!",
        "reason_drop": "Sudden price drop of <b>−{pct}%</b> — now <b>{price}</b>!",
        "alert_text": "🔥 <b>DISCOUNT ALERT!</b>\n\n🎮 <b>{title}</b>\n🏪 Store: <b>{store}</b>\n{reason}\n\n👉 {link}",
        "alert_link": "Get the Deal",
        "alert_upsell": "⚡ <i>Want price checks every 15 minutes? Upgrade to Pro in «⭐ Premium / Pro».</i>",
        "alert_share_btn": "📢 Tell friends",
        "alert_share_text": "🔥 {title} is on sale for {price} at {store}!",

        "wish_prompt": (
            "📥 <b>Import Steam Wishlist</b>\n\n"
            "Send your Steam profile link (e.g. <code>https://steamcommunity.com/id/your_id</code> or SteamID64).\n"
            "<i>Note: Make sure your Steam 'Game details' privacy setting is set to Public.</i>"
        ),
        "import_interrupted": "Wishlist import cancelled.",
        "wish_slots_full": "🚫 All slots are full ({count}/{limit}). Free up a slot or upgrade in /premium.",
        "wish_loading": "⏳ Fetching your Steam wishlist and checking prices...",
        "wish_err_profile": "Could not find this Steam profile. Check the URL or ID.",
        "wish_err_private": "Your Steam wishlist is private. Please set Game Details to Public in Steam privacy settings.",
        "wish_err_empty": "Your Steam wishlist is empty.",
        "wish_all_added": "All available games from your wishlist are already tracked!",
        "wish_nothing": "No paid/released games could be imported.",
        "wish_done_head": "✅ <b>Imported {n} games</b> (target set to −20% off current price):\n\n",
        "wish_more": "<i>...and {n} more games</i>\n",
        "wish_skipped": "Skipped free/unreleased games: {n}",
        "wish_left": "🔒 {n} more games in your wishlist — unlock unlimited slots in /premium!",
        "wish_autosync_hint": "💡 <i>Pro automatically syncs new games from your Steam wishlist every day.</i>",
        "sync_added": "🔄 <b>Steam Wishlist Auto-Sync</b>\nAdded <b>{n}</b> new games:\n\n{names}",

        "top_loading": "🔥 Fetching top deals...",
        "top_fail": "Could not load top deals. Try again later.",
        "top_head": "🔥 <b>Top Deals Right Now ({region})</b>\n\n",
        "top_item": "• <b>{title}</b> (−{disc}%)\n   <b>{price}</b> <s>{old}</s> · {link}\n\n",
        "open": "Steam",
        "top_foot": "👇 Tap a game below to start tracking it:",
        "btn_track": "➕ {title}",

        "free_loading": "🎁 Checking active giveaways...",
        "free_none": "No active free game giveaways found right now.",
        "free_head": "🎁 <b>Free Game Giveaways Right Now:</b>\n\n",
        "freebie_new": "🎁 <b>New Free Game Giveaway!</b>\n\n",
        "freebie_worth": " (worth {worth})",
        "freebie_store": "Platform",
        "freebie_until": "⏰ Ends: {end}",
        "freebie_take": "Claim for Free",

        "digest_head": "📰 <b>Weekly Gaming Digest</b>",
        "digest_drops": "📉 <b>Price drops on your watchlist this week:</b>",
        "digest_near": "🎯 <b>Closest to your target price:</b>",
        "digest_near_item": "{name}: now {cur} (target {target})",
        "digest_nogames": "Add games to your watchlist to see weekly price trends here!",
        "digest_top": "🔥 <b>Best deals of the week:</b>",
        "digest_free": "🎁 <b>Still available for free:</b>",
        "digest_foot": "Manage notifications in /store.",
        "ad_label": "Sponsored",
        "sale_soon": "📅 <b>{name} starts in {days} days ({date})!</b>",
        "sale_start": "🎉 <b>{name} is LIVE!</b> Runs until {end}.",
        "sale_games_head": "Check games on your watchlist:",
        "goal_short": "goal",

        "reg_usage": "Enter a game title: <code>/regions Cyberpunk 2077</code>",
        "reg_notfound": "Could not find this game or regional prices.",
        "reg_head": "🌍 <b>Steam Regional Prices: {name}</b>\n",
        "reg_best": "\n💡 Cheapest in <b>{region}</b> (<b>{pct}%</b> cheaper).",
        "reg_note": "\n<i>Converted to USD at current rates for comparison.</i>",

        "inline_hint": "Type a game name to search...",
        "was": "was",
        "inline_track": "🔔 Track Price",

        "ref_notify_new": "👤 Someone joined via your referral link! You'll get your bonus once they add their first game.",
        "ref_notify_active": "🎉 Your friend added their first game! You earned <b>+1 slot</b> ({active}/{need} to Premium).",
        "ref_bonus_me": "🎁 You joined via a friend's invite and received <b>+1 bonus game slot</b>!",
        "ref_premium_forever": "🏆 <b>Congrats!</b> You invited enough friends and unlocked <b>Lifetime Premium</b>!",
        "ref_premium_days": "🏆 <b>Congrats!</b> For inviting {need} friends, you unlocked <b>Premium for {days} days</b>!",
        "ref_status_tier": "Your status: <b>{label}</b> (unlimited slots)",
        "ref_status_slots": "Bonus slots: <b>+{bonus}</b> (total available: <b>{slots}</b>)",
        "reward_forever": "Lifetime Premium",
        "reward_days": "{days}-day Premium",
        "ref_share_btn": "📤 Invite a Friend",
        "ref_share_text": "Check out this bot that tracks Steam game discounts and free giveaways:",
        "ref_text": (
            "👥 <b>Referral Program</b>\n\n"
            "• For each friend who adds at least 1 game, you both get <b>+1 slot</b>.\n"
            "• Invite <b>{need} friends</b> to unlock <b>{reward}</b> for free!\n\n"
            "Joined: <b>{reg}</b> · Active: <b>{active}/{need}</b>\n"
            "{status}\n\n"
            "🔗 Your invite link:\n<code>{link}</code>"
        ),

        "tier_free": "Free",
        "tier_premium": "Premium",
        "tier_pro": "PRO 🚀",
        "status_free": "Free (basic)",
        "status_premium_forever": "Lifetime Premium ⭐",
        "status_premium_until": "Premium until {date} ⭐",
        "status_pro": "PRO until {date} 🚀",
        "prem_text": (
            "⭐ <b>Plans & Features</b>\n\n"
            "Current status: <b>{status}</b>\n"
            "Slots used: <b>{used} / {slots}</b>\n\n"
            "🆓 <b>Free:</b> up to {free_slots} games, checked every {free_h}h.\n"
            "⭐ <b>Premium ({prem} ⭐ lifetime):</b> unlimited games, full Steam wishlist import, ad-free.\n"
            "🚀 <b>Pro (from {pro} ⭐ / 30d):</b> checks every <b>{mins} min</b>, smart alerts on {pct}%+ drops, daily Steam wishlist auto-sync & priority support."
        ),
        "btn_plan_premium": "⭐ Lifetime Premium — {stars} ⭐",
        "btn_plan_pro30": "🚀 Pro 30 Days — {stars} ⭐",
        "btn_plan_pro365": "🚀 Pro 1 Year — {stars} ⭐",
        "btn_plan_proref": "🎁 Pro 30d (Friend Discount) — {stars} ⭐",
        "btn_plan_sub": "🔄 Pro Subscription (Auto-renew) — {stars} ⭐",
        "btn_donate": "☕ {stars} ⭐",
        "precheckout_bad": "This plan is currently unavailable.",
        "paid_ok": "🎉 <b>Payment successful!</b>",
        "paid_premium": "<b>Lifetime Premium</b> is now active — all limits removed!",
        "paid_pro": "<b>PRO</b> is now active until <b>{date}</b> (price checks every {mins} min)!",
        "paid_donate": "Thank you for supporting the bot! ❤️",
        "granted": "🎁 An admin granted you <b>PRO access for {days} days</b>!",

        "support_unavailable": "Support is temporarily unavailable.",
        "support_prompt": "🆘 Send your question or message in one post — we'll reply right here:",
        "support_paynote": "\n<i>If it's about a Stars payment, please include details.</i>",
        "support_cancelled": "Support request cancelled.",
        "support_wait": "Please wait 30 seconds before sending another message.",
        "support_sent": "✅ Message sent! We will reply right here in this chat.",
        "support_fail": "Failed to send message. Please try again later.",
        "support_reply_head": "💬 <b>Support Reply:</b>",
        "support_reply_btn": "↩️ Reply to Support",
                "cmd_terms": "Terms of service & disclaimer",
        "terms_text": (
            "ℹ️ <b>About & Terms of Service</b>\n\n"
            "• <b>Not a store:</b> this bot only tracks public prices across Steam, Epic Games, GOG, and other platforms. Purchases are made directly on store websites.\n"
            "• <b>Price accuracy:</b> prices, regional availability, and discounts may change at any time without notice.\n"
            "• <b>Affiliate links:</b> some links may contain affiliate tags that support development at no extra cost to you.\n"
            "• <b>Subscriptions & Stars:</b> Premium/Pro features are digital goods. For payment support, use /paysupport."
        ),
               "prem_disclaimer": "\n\n💡 <i>If you get an app store payment error when buying Stars, top up your balance via the official @PremiumBot or Telegram Web.</i>\n\n<i>By purchasing a plan, you agree to our Terms of Service (/terms). The bot tracks prices and does not sell games directly.</i>",
    },
}

MENU_KEYS = ("add", "list", "top", "free", "wish", "ref", "store", "premium", "support")

BTN_TEXTS = {
    key: {STRINGS[lang]["menu_" + key] for lang in STRINGS}
    for key in MENU_KEYS
}

ALL_BUTTONS = {text for texts in BTN_TEXTS.values() for text in texts}


def t(lang: str, key: str, **kwargs) -> str:
    table = STRINGS.get(lang) or STRINGS["ru"]
    text = table.get(key) or STRINGS["ru"].get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except KeyError:
            return text
    return text
