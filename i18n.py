"""Тексты интерфейса бота (RU / EN) и кнопки главного меню."""

STRINGS = {
    "ru": {
        # Главное меню (кнопки)
        "menu_add": "➕ Добавить игру",
        "menu_list": "📋 Мои игры",
        "menu_top": "🔥 Топ скидок",
        "menu_free": "🎁 Раздачи",
        "menu_coop": "👥 С другом",
        "menu_lowpc": "💻 Слабый ПК",
        "menu_quiz": "🎯 Угадай игру",
        "menu_wish": "📥 Вишлист Steam",
        "menu_ref": "🤝 Друзья и бонусы",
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
        "cmd_quiz": "Хардкорная викторина по кадрам игр",
        "cmd_premium": "Тарифы Premium и Pro",
        "cmd_ref": "Пригласить друзей",
        "cmd_support": "Написать в поддержку",
        "cmd_terms": "Условия сервиса и дисклеймер",

        # Старт и группы
        "start_text": (
            "Привет! Я — <b>Лови Скидку</b> 🎮\n\n"
            "Я слежу за ценами в Steam, Epic Games, GOG и других магазинах, "
            "чтобы ты покупал игры по самой низкой цене.\n\n"
            "• Нажми <b>«➕ Добавить игру»</b> или напиши <code>/add Ведьмак 3 10</code>\n"
            "• Сравнивай цены по регионам через <code>/regions Cyberpunk 2077</code>\n"
            "• Проверь знания игр в викторине <b>«🎯 Угадай игру»</b> и получи бонусы!"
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
        "btn_digest_on": "📰 Пятничный дайджест: Вкл",
        "btn_digest_off": "📰 Пятничный дайджест: Выкл",
        "btn_sales_on": "📅 Напоминания о распродажах: Вкл",
        "btn_sales_off": "📅 Напоминания о распродажах: Выкл",
        "btn_lang": "🗣 Язык: Русский (Switch to EN)",
        "toast_store_steam": "Теперь ищу только в Steam",
        "toast_store_all": "Теперь ищу во всех магазинах",
        "toast_region": "Регион изменён: {name}",
        "toast_free_on": "Уведомления о раздачах включены",
        "toast_free_off": "Уведомления о раздачах выключены",
        "toast_digest_on": "Пятничный дайджест включён",
        "toast_digest_off": "Пятничный дайджест выключен",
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
        "hint_region": "\n💡 Для регионов РФ/КЗ/УА проверяется только каталог Steam.",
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
        "btn_regions": "🌍 Сравнить цены в СНГ / РФ / КЗ / УА",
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

        # Топ скидок и подборки
        "top_loading": "🔥 Собираю лучшие скидки в регионе...",
        "top_fail": "Не удалось загрузить топ скидок. Попробуй чуть позже.",
        "top_head": "🔥 <b>Топ скидок прямо сейчас ({region})</b>\n\n",
        "coop_loading": "👥 Ищу лучшие кооперативные и сетевые игры со скидками...",
        "coop_head": "👥 Во что поиграть с другом со скидкой ({region})\n\n",
        "lowpc_loading": "💻 Подбираю культовые хиты для слабого ПК со скидками...",
        "lowpc_head": "💻 Хиты для слабого ПК со скидкой ({region})\n\n",
        "top_item": "• {title} (−{disc}%)\n   {price} {old} · {link}\n\n",
        "open": "Steam",
        "top_foot": "👇 Нажми на игру ниже, чтобы начать отслеживать её цену:",
        "btn_track": "➕ {title}",
        
        # Викторина
        "quiz_loading": "🎯 Подбираю сложный игровой кадр...",
        "quiz_fail": "Не удалось загрузить кадр из Steam. Попробуй нажать ещё раз!",
        "quiz_caption": (
            "🎯 Угадай игру по кадру!\n"
            "🏆 Ранг: {rank} · XP: {xp} · Серия: {streak}/{need}\n\n"
            "Собери серию из {need} правильных ответов подряд и получи 3 дня Premium бесплатно!"
        ),
        "quiz_win": (
            "✅ Верно! Это {title}!\n"
            "⚡ +25 XP (всего: {xp} XP, ранг: {rank})\n"
            "🔥 Текущая серия: {streak}/{need}"
        ),
        "quiz_prize": "\n\n🏆 ПОЗДРАВЛЯЕМ! За серию из {need} побед подряд ты получил 3 дня Premium бесплатно!",
        "quiz_lose": (
            "❌ Мимо! Это была игра {title}.\n"
            "💔 Серия сброшена (твой рекорд: {best})."
        ),
        "quiz_next": "➡️ Следующий кадр",
        "quiz_expired": "Этот раунд уже завершён. Нажми «🎯 Угадай игру» для нового!",
        
        # Раздачи
        "free_loading": "🎁 Проверяю актуальные раздачи...",
        "free_none": "Сейчас активных бесплатных раздач не найдено.",
        "free_head": "🎁 Бесплатные раздачи игр прямо сейчас:\n\n",
        "freebie_new": "🎁 Новая бесплатная раздача!\n\n",
        "freebie_worth": " (обычно {worth})",
        "freebie_store": "Платформа",
        "freebie_until": "⏰ До: {end}",
        "freebie_take": "Забрать бесплатно",
        
        # Пятничный дайджест и распродажи
        "digest_head": "📰 Пятничный игровой дайджест 🔥",
        "digest_drops": "📉 Подешевели за неделю из твоего списка:",
        "digest_near": "🎯 Ближе всего к твоей цели:",
        "digest_near_item": "{name}: сейчас {cur} (цель {target})",
        "digest_nogames": "Добавь игры в отслеживание, чтобы видеть здесь динамику цен!",
        "digest_top": "🔥 Лучшие скидки перед выходными:",
        "digest_free": "🎁 Забери бесплатно на выходные:",
        "digest_foot": "Управлять рассылками можно в /store.",
        "ad_label": "Партнёрский блок",
        "sale_soon": "📅 Через {days} дн. ({date}) стартует {name}!",
        "sale_start": "🎉 Сегодня стартовала {name}! Продлится до {end}.",
        "sale_games_head": "Проверь игры из твоего списка:",
        "goal_short": "цель",
        
        # Сравнение регионов
        "reg_usage": "Введи название игры: /regions Cyberpunk 2077",
        "reg_notfound": "Не удалось найти игру или цены по регионам.",
        "reg_head": "🌍 Сравнение цен SteamDB: {name}\n",
        "reg_unavail": "Недоступно в регионе",
        "reg_best": "\n💡 Выгоднее всего в {region} (дешевле на {pct}%).",
        "reg_note": "\nБаза сравнения — СНГ ($). В таблице: местная цена → в $ → разница.",
        
        # Inline-режим
        "inline_hint": "Введи название игры для поиска...",
        "was": "было",
        "inline_track": "🔔 Отслеживать скидку",
        
        # Рефералка
        "ref_notify_new": "👤 По твоей ссылке перешёл новый пользователь! Бонус начислится, как только он добавит первую игру.",
        "ref_notify_active": "🎉 Твой друг добавил первую игру! Тебе начислен +1 слот ({active}/{need} до Premium).",
        "ref_bonus_me": "🎁 Ты перешёл по приглашению друга и получил +1 бонусный слот для игр!",
        "ref_premium_forever": "🏆 Поздравляем! Ты пригласил достаточно друзей и получил Premium навсегда!",
        "ref_premium_days": "🏆 Поздравляем! За приглашение {need} друзей тебе начислен Premium на {days} дн.!",
        "ref_status_tier": "Твой статус: {label} (безлимит слотов)",
        "ref_status_slots": "Бонусных слотов: +{bonus} (всего доступно: {slots})",
        "reward_forever": "Premium навсегда",
        "reward_days": "Premium на {days} дн.",
        "ref_share_btn": "📤 Пригласить друга",
        "ref_share_text": "Лови крутого бота, который сам следит за скидками на игры в Steam и присылает раздачи:",
        "ref_text": (
            "🤝 Реферальная программа\n\n"
            "• За каждого друга, который добавит хотя бы 1 игру, вы оба получаете +1 слот.\n"
            "• Пригласи {need} друзей и получи {reward} бесплатно!\n\n"
            "Перешли по ссылке: {reg} · Активных: {active}/{need}\n"
            "{status}\n\n"
            "🔗 Твоя ссылка:\n{link}"
        ),
        
               # --- ДОБАВИТЬ В STRINGS["ru"] (заменить блок Тарифы и оплата и добавить ключи ниже) ---
        "sub_btn_channel": "📢 Подписаться на канал",
        "sub_btn_check": "✅ Я подписался, проверить",
        "sub_ok_toast": "🎉 Подписка подтверждена! Бонусы разблокированы.",
        "sub_no_toast": "❌ Подписка пока не найдена. Подпишись на канал и нажми проверку!",
        "top_sub_lock": (
            "\n🔒 <b>Ещё {hidden} скрытых скидок дня</b> доступны подписчикам нашего канала!\n"
            "Подпишись — это бесплатно и сразу откроет весь топ + 2 доп. слота для игр 👇"
        ),
        "quiz_daily_limit": (
            "⏳ Бесплатные попытки на сегодня закончились (<b>{used}/{limit}</b>).\n\n"
            "{hint}"
        ),
        "quiz_limit_sub_hint": "📢 Подпишись на наш канал — лимит сразу вырастет до <b>{sub_limit} попыток</b> в день (а на Premium/Pro — безлимит)!",
        "quiz_limit_prem_hint": "⭐ Хочешь играть без ограничений 24/7? Сними лимит в разделе <b>«⭐ Premium / Pro»</b>!",
        "slot_cooldown_note": "\n⏳ <i>1 слот сейчас «остывает» после удаления игры (освободится через {hours} ч. {mins} мин.). На Premium/Pro кулдауна нет.</i>",
        "slots_full_sub": (
            "🚫 Заняты все слоты: <b>{count}/{limit}</b>.{cd}\n\n"
            "💡 <b>Подпишись на наш канал</b> — мы сразу подарим тебе <b>+{bonus} бесплатных слота</b> (будет {new_limit} игр)!\n"
            "Или расширь лимит до 20 / безлимита в <b>«⭐ Premium / Pro»</b>."
        ),
        "gift_kz_ok": "🎁 Гифт КЗ → РФ: <b>пройдёт без проблем</b> (разница {pct}%, лимит Steam — 10%).",
        "gift_kz_diff": "🎁 Гифт КЗ → РФ: <b>не пройдёт</b> (в КЗ дешевле на {pct}%, превышает лимит 10%).",
        "gift_kz_blocked": "🎁 Гифт КЗ → РФ: <b>недоступен</b> (игра заблокирована издателем в РФ).",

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
            "🆓 <b>Free:</b> до {free_slots} игр (или 5 за подписку на канал), проверка раз в {free_h} ч.\n"
            "⭐ <b>Premium (от {prem} ⭐ / 30 дн.):</b> до 20 игр, проверка каждые 30 мин., полный импорт вишлиста, без кулдауна слотов и рекламы.\n"
            "🚀 <b>Pro (от {pro} ⭐ / 30 дн.):</b> безлимит игр, проверка каждые {mins} мин., умные алерты при обвале на {pct}%+, ежедневная автосинхронизация вишлиста и приоритет в поддержке."
        ),
        "btn_plan_prem30": "⭐ Premium 30 дн. — {stars} ⭐",
        "btn_plan_prem90": "⭐ Premium 90 дн. (−20%) — {stars} ⭐",
        "btn_plan_pro30": "🚀 Pro 30 дн. — {stars} ⭐",
        "btn_plan_pro365": "👑 Pro Годовой (−60%) — {stars} ⭐",
        "btn_plan_proref": "🎁 Pro 30 дн. (скидка друга) — {stars} ⭐",
        "btn_plan_sub": "🔄 Pro автопродление — {stars} ⭐",
        "btn_donate": "☕ Поддержать ({stars} ⭐)",
        "precheckout_bad": "Этот тариф сейчас недоступен.",
        "paid_ok": "🎉 Оплата прошла успешно!",
        "paid_premium": "Тебе активирован <b>Premium до {date}</b> — лимит увеличен до 20 игр, проверка каждые 30 мин.!",
        "paid_pro": "Тебе активирован <b>PRO до {date}</b> (безлимит и проверка цен каждые {mins} мин.)!",
        "paid_donate": "Спасибо за поддержку развития бота! ❤️",
        "granted": "🎁 Администратор выдал тебе PRO-доступ на {days} дн.!",

        
        # Поддержка
        "support_unavailable": "Служба поддержки временно недоступна.",
        "support_prompt": "🆘 Напиши свой вопрос или сообщение одним постом — мы ответим прямо здесь в боте:",
        "support_paynote": "\nЕсли вопрос по оплате Stars, укажи детали платежа.",
        "support_cancelled": "Обращение в поддержку отменено.",
        "support_wait": "Подожди 30 секунд перед отправкой следующего сообщения.",
        "support_sent": "✅ Сообщение отправлено! Мы ответим тебе прямо в этот чат.",
        "support_fail": "Не удалось отправить сообщение. Попробуй позже.",
        "support_reply_head": "💬 Ответ от поддержки:",
        "support_reply_btn": "↩️ Ответить поддержке",
        "terms_text": (
            "ℹ️ О сервисе и условия использования\n\n"
            "• Не является магазином: бот лишь отслеживает открытые цены в Steam, Epic Games, GOG и других площадках. Покупка происходит напрямую на сайтах магазинов.\n"
            "• Актуальность цен: цены, региональная доступность и наличие скидок могут меняться магазинами в любой момент без предупреждения.\n"
            "• Партнёрские ссылки: часть ссылок может содержать партнёрские метки — это помогает развивать проект и не влияет на цену для вас.\n"
            "• Подписки и Stars: доступ к функциям Premium/Pro предоставляется в цифровом виде. По вопросам платежей обращайтесь в /paysupport."
        ),
        "prem_disclaimer": "\n\n💡 Если при покупке Stars в приложении возникает ошибка оплаты — пополните баланс звёзд через официального бота @PremiumBot или веб-версию Telegram.\n\nОплачивая тариф, вы соглашаетесь с условиями сервиса (/terms). Бот не продаёт игры, а отслеживает цены.",
    },
    
    "en": {
        "menu_add": "➕ Add Game",
        "menu_list": "📋 My Games",
        "menu_top": "🔥 Top Deals",
        "menu_free": "🎁 Freebies",
        "menu_coop": "👥 Co-op Deals",
        "menu_lowpc": "💻 Low-Spec PC",
        "menu_quiz": "🎯 Guess Game",
        "menu_wish": "📥 Steam Wishlist",
        "menu_ref": "🤝 Referrals",
        "menu_store": "⚙️ Settings",
        "menu_premium": "⭐ Premium / Pro",
        "menu_support": "🆘 Support",
        
        "cmd_start": "Start the bot",
        "cmd_add": "Track a game price",
        "cmd_list": "Your tracked games",
        "cmd_top": "Best deals right now",
        "cmd_free": "Free game giveaways",
        "cmd_regions": "Compare Steam regional prices",
        "cmd_quiz": "Hardcore screenshot quiz",
        "cmd_premium": "Premium & Pro plans",
        "cmd_ref": "Invite friends",
        "cmd_support": "Contact support",
        "cmd_terms": "Terms of service & disclaimer",
        
        "start_text": (
            "Hi! I'm Catch the Discount 🎮\n\n"
            "I track game prices across Steam, Epic Games, GOG and more so you never overpay.\n\n"
            "• Tap «➕ Add Game» or send /add Cyberpunk 2077 15\n"
            "• Compare regional prices via /regions Cyberpunk 2077\n"
            "• Test your gaming skills in «🎯 Guess Game» to win free Premium!"
        ),
        "settings_hint": "⚙️ Quick search & notification settings:",
        "group_start": (
            "Hi! I track game discounts and giveaways 🎮\n"
            "A group admin can subscribe this chat to freebie alerts using /subscribe."
        ),
        "grp_only_groups": "This command works in group chats only.",
        "grp_admin_only": "Only group admins can manage subscriptions.",
        "grp_sub_ok": "✅ This group is now subscribed to free game giveaways!",
        "grp_unsub_ok": "❌ Group giveaway alerts disabled.",
        
        "settings_text": "⚙️ Settings\n\nStore mode: {mode}\nPrice region: {region}",
        "mode_steam": "Steam Only",
        "mode_all": "All Stores",
        "btn_store_steam": "🎮 Stores: Steam Only",
        "btn_store_all": "🌐 Stores: All (Steam, Epic, GOG...)",
        "btn_region": "🌍 Region: {name}",
        "btn_free_on": "🎁 Giveaways: ON",
        "btn_free_off": "🎁 Giveaways: OFF",
        "btn_digest_on": "📰 Friday Digest: ON",
        "btn_digest_off": "📰 Friday Digest: OFF",
        "btn_sales_on": "📅 Sale Reminders: ON",
        "btn_sales_off": "📅 Sale Reminders: OFF",
        "btn_lang": "🗣 Language: English (Переключить на RU)",
        "toast_store_steam": "Now searching Steam only",
        "toast_store_all": "Now searching all stores",
        "toast_region": "Region changed: {name}",
        "toast_free_on": "Giveaway alerts enabled",
        "toast_free_off": "Giveaway alerts disabled",
        "toast_digest_on": "Friday digest enabled",
        "toast_digest_off": "Friday digest disabled",
        "toast_sales_on": "Sale reminders enabled",
        "toast_sales_off": "Sale reminders disabled",
        "toast_lang": "Язык переключён на русский",
        "lang_changed": "✅ Interface language: English",
        
        "add_prompt": "🎮 Enter the game title (e.g. The Witcher 3, GTA 5, Rust):",
        "cancel_btn": "❌ Cancel",
        "cancelled": "Cancelled.",
        "send_text": "Please send the game name as text.",
        "add_interrupted": "Adding game cancelled.",
        "price_prompt": "💰 Game: {title}\nEnter your target price in {symbol} (e.g. {example}):",
        "bad_price": "❌ Please enter a valid number (e.g. 15).",
        "add_usage": "Usage: /add Game_Title Target_Price\nExample: /add Cyberpunk 2077 15",
        "searching": "🔎 Searching for {title}...",
        "hint_only_steam": "\n💡 Steam Only filter is ON — try switching to All Stores in /store.",
        "hint_region": "\n💡 Only Steam catalog is checked for RU/KZ/UA regions.",
        "not_found": "😕 Game not found or unavailable in your region.{hint}",
        "updated": "🔄 Updated!\nGame: {title}\nNew target: {target} (current: {price} on {store})",
        "slots_full": (
            "🚫 All tracking slots are full: {count}/{limit}.\n\n"
            "Remove a game in «📋 My Games», invite friends for bonus slots, or upgrade to Premium / Pro!"
        ),
        "hist_note": "\n📉 Historical low: {low}",
        "hist_note_wait": " (your target is below the record low — might take a while)",
        "verdict_best": "🔥 Verdict: All-time low price — grab it now!",
        "verdict_good": "👍 Verdict: Great deal, very close to historical low.",
        "verdict_wait": "⏳ Verdict: It has been cheaper before — worth waiting.",
        "cheaper_now": (
            "🔥 Great news!\n"
            "{title} is already {price} ({store}) — below your target ({target})!{note}\n\n"
            "👉 {link}"
        ),
        "added": (
            "✅ Added to watchlist!\n"
            "Game: {title}\n"
            "Current best: {price} ({store})\n"
            "Your target: {target}{note}"
        ),
        "open_store": "Open in Store",
        "upsell_pro": "💡 Pro checks prices every 15 minutes and sends smart alerts on sudden price drops.",
        "trial_granted": (
            "🎁 Welcome Gift!\n"
            "We unlocked a free {days}-day Pro trial for you — price checks every {mins} min & smart drop alerts!"
        ),
        "qadd_fail": "Could not fetch price for this game in your region.",
        "qadd_toast": "Adding to watchlist...",
        "btn_regions": "🌍 Compare CIS / RU / KZ / UA Prices",
        "btn_share_game": "📤 Share with a friend",
        "share_game_text": "{name} is currently {price}! Tracking game deals with this bot:",
        
        "list_head": "📋 Your Games ({n}) · Page {page}/{pages}\n\n",
        "shop": "Store",
        "list_goal": "Target: {target} · Current: {cur}",
        "btn_refresh": "🔄 Refresh Prices Now",
        "btn_delete": "🗑 {name}",
        "list_empty": "Your watchlist is empty. Tap «➕ Add Game» to start!",
        "list_empty_after": "Your watchlist is now empty.",
        "game_deleted": "Game removed",
        "list_wait": "Please wait {sec}s before refreshing again.",
        "list_updating": "Updating prices...",
        "list_updated": "\n✅ Updated {n} games",
        
        "reason_hist": "Dropped to an all-time low — {price}!",
        "reason_target": "Hit your target price: {price} (goal: {target})!",
        "reason_drop": "Sudden price drop of −{pct}% — now {price}!",
        "alert_text": "🔥 DISCOUNT ALERT!\n\n🎮 {title}\n🏪 Store: {store}\n{reason}\n\n👉 {link}",
        "alert_link": "Get the Deal",
        "alert_upsell": "⚡ Want price checks every 15 minutes? Upgrade to Pro in «⭐ Premium / Pro».",
        "alert_share_btn": "📢 Tell friends",
        "alert_share_text": "🔥 {title} is on sale for {price} at {store}!",
        
        "wish_prompt": (
            "📥 Import Steam Wishlist\n\n"
            "Send your Steam profile link (e.g. steamcommunity.com or SteamID64).\n"
            "Note: Make sure your Steam 'Game details' privacy setting is set to Public."
        ),
        "import_interrupted": "Wishlist import cancelled.",
        "wish_slots_full": "🚫 All slots are full ({count}/{limit}). Free up a slot or upgrade in /premium.",
        "wish_loading": "⏳ Fetching your Steam wishlist and checking prices...",
        "wish_err_profile": "Could not find this Steam profile. Check the URL or ID.",
        "wish_err_private": "Your Steam wishlist is private. Please set Game Details to Public in Steam privacy settings.",
        "wish_err_empty": "Your Steam wishlist is empty.",
        "wish_all_added": "All available games from your wishlist are already tracked!",
        "wish_nothing": "No paid/released games could be imported.",
        "wish_done_head": "✅ Imported {n} games (target set to −20% off current price):\n\n",
        "wish_more": "...and {n} more games\n",
        "wish_skipped": "Skipped free/unreleased games: {n}",
        "wish_left": "🔒 {n} more games in your wishlist — unlock unlimited slots in /premium!",
        "wish_autosync_hint": "💡 Pro automatically syncs new games from your Steam wishlist every day.",
        "sync_added": "🔄 Steam Wishlist Auto-Sync\nAdded {n} new games:\n\n{names}",
        
        "top_loading": "🔥 Fetching top deals...",
        "top_fail": "Could not load top deals. Try again later.",
        "top_head": "🔥 Top Deals Right Now ({region})\n\n",
        "coop_loading": "👥 Finding best co-op & multiplayer deals...",
        "coop_head": "👥 Best Co-op Games on Sale ({region})\n\n",
        "lowpc_loading": "💻 Finding classic low-spec PC hits on sale...",
        "lowpc_head": "💻 Low-Spec PC Hits on Sale ({region})\n\n",
        "top_item": "• {title} (−{disc}%)\n   {price} {old} · {link}\n\n",
        "open": "Steam",
        "top_foot": "👇 Tap a game below to start tracking it:",
        "btn_track": "➕ {title}",
        
        "quiz_loading": "🎯 Loading a cropped gameplay screenshot...",
        "quiz_fail": "Could not fetch a screenshot from Steam. Please try again!",
        "quiz_caption": (
            "🎯 Guess the Game from the Screenshot!\n"
            "🏆 Rank: {rank} · XP: {xp} · Streak: {streak}/{need}\n\n"
            "Get {need} correct answers in a row to win 3 days of free Premium!"
        ),
        "quiz_win": (
            "✅ Correct! It's {title}!\n"
            "⚡ +25 XP (total: {xp} XP, rank: {rank})\n"
            "🔥 Current streak: {streak}/{need}"
        ),
        "quiz_prize": "\n\n🏆 CONGRATULATIONS! For a {need}-win streak you unlocked 3 days of free Premium!",
        "quiz_lose": (
            "❌ Wrong! That was {title}.\n"
            "💔 Streak reset (your best: {best})."
        ),
        "quiz_next": "➡️ Next Screenshot",
        "quiz_expired": "This round has already ended. Tap «🎯 Guess Game» for a new one!",
        
        "free_loading": "🎁 Checking active giveaways...",
        "free_none": "No active free game giveaways found right now.",
        "free_head": "🎁 Free Game Giveaways Right Now:\n\n",
        "freebie_new": "🎁 New Free Game Giveaway!\n\n",
        "freebie_worth": " (worth {worth})",
        "freebie_store": "Platform",
        "freebie_until": "⏰ Ends: {end}",
        "freebie_take": "Claim for Free",
        
        "digest_head": "📰 Friday Gaming Digest 🔥",
        "digest_drops": "📉 Price drops on your watchlist this week:",
        "digest_near": "🎯 Closest to your target price:",
        "digest_near_item": "{name}: now {cur} (target {target})",
        "digest_nogames": "Add games to your watchlist to see weekly price trends here!",
        "digest_top": "🔥 Top weekend deals:",
        "digest_free": "🎁 Still available for free this weekend:",
        "digest_foot": "Manage notifications in /store.",
        "ad_label": "Sponsored",
        "sale_soon": "📅 {name} starts in {days} days ({date})!",
        "sale_start": "🎉 {name} is LIVE! Runs until {end}.",
        "sale_games_head": "Check games on your watchlist:",
        "goal_short": "goal",
        
        "reg_usage": "Enter a game title: /regions Cyberpunk 2077",
        "reg_notfound": "Could not find this game or regional prices.",
        "reg_head": "🌍 SteamDB Regional Prices: {name}\n",
        "reg_unavail": "Unavailable in region",
        "reg_best": "\n💡 Cheapest in {region} ({pct}% cheaper).",
        "reg_note": "\nBase: CIS ($). Table columns: Local price → USD → Diff.",
        
        "inline_hint": "Type a game name to search...",
        "was": "was",
        "inline_track": "🔔 Track Price",
        
        "ref_notify_new": "👤 Someone joined via your referral link! You'll get your bonus once they add their first game.",
        "ref_notify_active": "🎉 Your friend added their first game! You earned +1 slot ({active}/{need} to Premium).",
        "ref_bonus_me": "🎁 You joined via a friend's invite and received +1 bonus game slot!",
        "ref_premium_forever": "🏆 Congrats! You invited enough friends and unlocked Lifetime Premium!",
        "ref_premium_days": "🏆 Congrats! For inviting {need} friends, you unlocked Premium for {days} days!",
        "ref_status_tier": "Your status: {label} (unlimited slots)",
        "ref_status_slots": "Bonus slots: +{bonus} (total available: {slots})",
        "reward_forever": "Lifetime Premium",
        "reward_days": "{days}-day Premium",
        "ref_share_btn": "📤 Invite a Friend",
        "ref_share_text": "Check out this bot that tracks Steam game discounts and free giveaways:",
        "ref_text": (
            "👥 Referral Program\n\n"
            "• For each friend who adds at least 1 game, you both get +1 slot.\n"
            "• Invite {need} friends to unlock {reward} for free!\n\n"
            "Joined: {reg} · Active: {active}/{need}\n"
            "{status}\n\n"
            "🔗 Your invite link:\n{link}"
        ),
        
                       # --- ДОБАВИТЬ В STRINGS["en"] ---
        "sub_btn_channel": "📢 Join Channel",
        "sub_btn_check": "✅ I Joined, Check",
        "sub_ok_toast": "🎉 Subscription verified! Bonuses unlocked.",
        "sub_no_toast": "❌ Not subscribed yet. Join the channel first and tap Check!",
        "top_sub_lock": (
            "\n🔒 <b>{hidden} more hidden top deals</b> are unlocked for our channel subscribers!\n"
            "Join for free to see the full list + get 2 extra tracking slots 👇"
        ),
        "quiz_daily_limit": (
            "⏳ Daily free quiz attempts used up (<b>{used}/{limit}</b>).\n\n"
            "{hint}"
        ),
        "quiz_limit_sub_hint": "📢 Join our channel to boost your daily limit to <b>{sub_limit} rounds</b> (unlimited on Premium/Pro)!",
        "quiz_limit_prem_hint": "⭐ Want unlimited quiz rounds 24/7? Upgrade in <b>«⭐ Premium / Pro»</b>!",
        "slot_cooldown_note": "\n⏳ <i>1 slot is cooling down after a deletion (ready in {hours}h {mins}m). No cooldown on Premium/Pro.</i>",
        "slots_full_sub": (
            "🚫 All tracking slots are full: <b>{count}/{limit}</b>.{cd}\n\n"
            "💡 <b>Join our channel</b> to instantly unlock <b>+{bonus} free slots</b> ({new_limit} total)!\n"
            "Or upgrade to 20 / unlimited slots in <b>«⭐ Premium / Pro»</b>."
        ),
        "gift_kz_ok": "🎁 Gift KZ → RU: <b>allowed</b> ({pct}% price diff, within Steam's 10% limit).",
        "gift_kz_diff": "🎁 Gift KZ → RU: <b>blocked</b> (KZ is {pct}% cheaper, exceeds 10% limit).",
        "gift_kz_blocked": "🎁 Gift KZ → RU: <b>unavailable</b> (publisher restricted in RU).",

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
            "🆓 <b>Free:</b> up to {free_slots} games (5 if subscribed to channel), checked every {free_h}h.\n"
            "⭐ <b>Premium (from {prem} ⭐ / 30d):</b> up to 20 games, 30-min checks, full wishlist import, no slot cooldown & ad-free.\n"
            "🚀 <b>Pro (from {pro} ⭐ / 30d):</b> unlimited games, checks every {mins} min, smart alerts on {pct}%+ drops, daily wishlist auto-sync & priority support."
        ),
        "btn_plan_prem30": "⭐ Premium 30d — {stars} ⭐",
        "btn_plan_prem90": "⭐ Premium 90d (−20%) — {stars} ⭐",
        "btn_plan_pro30": "🚀 Pro 30d — {stars} ⭐",
        "btn_plan_pro365": "👑 Pro 1 Year (−60%) — {stars} ⭐",
        "btn_plan_proref": "🎁 Pro 30d (Friend Discount) — {stars} ⭐",
        "btn_plan_sub": "🔄 Pro Auto-Renew — {stars} ⭐",
        "btn_donate": "☕ Support ({stars} ⭐)",
        "precheckout_bad": "This plan is currently unavailable.",
        "paid_ok": "🎉 Payment successful!",
        "paid_premium": "<b>Premium is active until {date}</b> — 20 slots & 30-min checks unlocked!",
        "paid_pro": "<b>PRO is active until {date}</b> (unlimited slots & checks every {mins} min)!",
        "paid_donate": "Thank you for supporting the bot! ❤️",
        "granted": "🎁 An admin granted you PRO access for {days} days!",

        
        "support_unavailable": "Support is temporarily unavailable.",
        "support_prompt": "🆘 Send your question or message in one post — we'll reply right here:",
        "support_paynote": "\nIf it's about a Stars payment, please include details.",
        "support_cancelled": "Support request cancelled.",
        "support_wait": "Please wait 30 seconds before sending another message.",
        "support_sent": "✅ Message sent! We will reply right here in this chat.",
        "support_fail": "Failed to send message. Please try again later.",
        "support_reply_head": "💬 Support Reply:",
        "support_reply_btn": "↩️ Reply to Support",
        "terms_text": (
            "ℹ️ About & Terms of Service\n\n"
            "• Not a store: this bot only tracks public prices across Steam, Epic Games, GOG, and other platforms. Purchases are made directly on store websites.\n"
            "• Price accuracy: prices, regional availability, and discounts may change at any time without notice.\n"
            "• Affiliate links: some links may contain affiliate tags that support development at no extra cost to you.\n"
            "• Subscriptions & Stars: Premium/Pro features are digital goods. For payment support, use /paysupport."
        ),
        "prem_disclaimer": "\n\n💡 If you get an app store payment error when buying Stars, top up your balance via the official @PremiumBot or Telegram Web.\n\nBy purchasing a plan, you agree to our Terms of Service (/terms). The bot tracks prices and does not sell games directly.",
    },
}

MENU_KEYS = ("add", "list", "top", "free", "coop", "lowpc", "quiz", "wish", "ref", "store", "premium", "support")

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
