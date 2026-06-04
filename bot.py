# Привет :)

import asyncio
import time
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    Message, ReplyKeyboardMarkup, KeyboardButton, CallbackQuery
)
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from dotenv import load_dotenv
from datetime import datetime, timedelta
import database
from parser import parse_school_portal
import shutil
import psutil

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
WEB_AUTH_URL = os.getenv("WEB_AUTH_URL")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

COOLDOWNS: dict[int, float] = {}
ANTI_SPAM_SEC = 4

BOT_START_TIME = time.time()

MESSAGES = {
    "ru": {
        "start": "👋 Привет! Я бот для быстрого просмотра расписания International School.\n\nПожалуйста, выбери язык интерфейса:",
        "lang_selected": "🇷🇺 Выбран русский язык интерфейса!",
        "main_menu": "Главное меню. Используйте кнопки ниже:",
        "btn_today": "📅 Расписание на сегодня",
        "btn_pick_date": "📅 Выбрать дату",
        "btn_update": "🔄 Обновить данные",
        "btn_delete": "❌ Удалить аккаунт",
        "btn_lang": "🌐 Сменить язык / Change language",
        "auth_inline": "🔐 Войти через ISS Портал",
        "auth_req": "🔗 Чтобы связать аккаунт или изменить данные, перейдите по кнопке ниже:",
        "deleted": "🗑️ *Ваши учетные данные успешно удалены из базы данных.*",
        "no_acc_to_delete": "❌ *У вас нет привязанного аккаунта!*\n\nВы можете привязать его прямо сейчас, используя кнопку ниже:",
        "pick_date_msg": "📅 Выберите день, за который хотите посмотреть расписание:",
        "no_acc": "❌ *Ошибка авторизации!*\n\nНе удалось зайти в личный кабинет. Обновите данные через кнопку авторизации.",
        "no_lessons": "📭 На выбранный день уроков в календаре не найдено.",
        "today_word": "сегодня",
        "tomorrow_word": "завтра",
        "wait_msg": "⏳ Пожалуйста, подождите немного перед следующим запросом.",
        "schedule_title": "📅 *Расписание на {day}:*\n\n{lessons}",
        "auth_success": "🎉 <b>Авторизация успешна!</b>\n\nВаш школьный аккаунт успешно привязан к боту."
    },
    "en": {
        "start": "👋 Hello! I am a schedule bot for International School.\n\nPlease, choose your interface language:",
        "lang_selected": "🇺🇸 English language selected!",
        "main_menu": "Main menu. Use the buttons below:",
        "btn_today": "📅 Timetable for today",
        "btn_pick_date": "📅 Select date", 
        "btn_update": "🔄 Update credentials",
        "btn_delete": "❌ Delete account",
        "btn_lang": "🌐 Сменить язык / Change language",
        "auth_inline": "🔐 Login via ISS Portal",
        "auth_req": "🔗 To link your account or change credentials, click the button below:",
        "deleted": "🗑️ *Your credentials have been successfully deleted from the database.*",
        "no_acc_to_delete": "❌ *You don't have a linked account!*\n\nYou can link your account right now using the button below:",
        "pick_date_msg": "📅 Select the day you want to view the timetable for:",
        "no_acc": "❌ *Authorization Error!*\n\nCould not access your portal. Please update data using the login button.",
        "no_lessons": "📭 No lessons found in the calendar for the selected day.",
        "today_word": "today",
        "tomorrow_word": "tomorrow",
        "wait_msg": "⏳ Please wait a few seconds before the next request.",
        "schedule_title": "📅 *Timetable for {day}:*\n\n{lessons}",
        "auth_success": "🎉 <b>Authorization successful!</b>\n\nYour school account has been successfully linked."
    }
}

# ──────────────────────────── KEYBOARDS ────────────────────────────

def get_main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    kb = [
        [
            KeyboardButton(text=MESSAGES[lang]["btn_today"]),
            KeyboardButton(text=MESSAGES[lang]["btn_pick_date"]),
        ],
        [
            KeyboardButton(text=MESSAGES[lang]["btn_update"]),
            KeyboardButton(text=MESSAGES[lang]["btn_lang"])
        ],
        [
            KeyboardButton(text=MESSAGES[lang]["btn_delete"])
        ]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def get_auth_inline_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Кнопка-ссылка на веб-форму авторизации."""
    url_with_lang = f"{WEB_AUTH_URL}?lang={lang}"
    kb = [[InlineKeyboardButton(text=MESSAGES[lang]["auth_inline"], url=url_with_lang)]]
    return InlineKeyboardMarkup(inline_keyboard=kb)

def get_lang_inline_keyboard() -> InlineKeyboardMarkup:
    kb = [
        [
            InlineKeyboardButton(text="🇷🇺 Русский", callback_data="set_lang_ru"),
            InlineKeyboardButton(text="🇺🇸 English", callback_data="set_lang_en")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

def get_date_picker_inline_keyboard(lang: str) -> InlineKeyboardMarkup:
    kb = []
    today = datetime.now()
    
    weekdays_ru = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    weekdays_en = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    weekdays = weekdays_ru if lang == "ru" else weekdays_en
    
    for i in range(7):
        target_date = today + timedelta(days=i)
        date_str = target_date.strftime("%d.%m")
        callback_data = f"sch_date_{target_date.strftime('%Y-%m-%d')}"
        
        if i == 0:
            label = f"📅 Сегодня ({date_str})" if lang == "ru" else f"📅 Today ({date_str})"
        elif i == 1:
            label = f"⏳ Завтра ({date_str})" if lang == "ru" else f"⏳ Tomorrow ({date_str})"
        else:
            day_name = weekdays[target_date.weekday()]
            label = f"{day_name} ({date_str})"
            
        kb.append([InlineKeyboardButton(text=label, callback_data=callback_data)])
        
    return InlineKeyboardMarkup(inline_keyboard=kb)

# ──────────────────────────── ANTI-SPAM ────────────────────────────

def check_antispam(user_id: int) -> bool:
    """Возвращает True, если с последнего запроса прошло достаточно времени."""
    current_time = time.time()
    if user_id in COOLDOWNS and current_time - COOLDOWNS[user_id] < ANTI_SPAM_SEC:
        return False
    COOLDOWNS[user_id] = current_time
    return True

# ──────────────────────────── HANDLERS ────────────────────────────

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user = message.from_user
    # Сохраняем полный профиль из Telegram - имя, юзернейм, язык системы
    database.register_user(
        tg_id=user.id,
        first_name=user.first_name or "",
        last_name=user.last_name or "",
        username=user.username or "",
        tg_lang=user.language_code or ""
    )
    database.log_event(user.id, "start")
    await message.answer(
        text=MESSAGES["en"]["start"],
        reply_markup=get_lang_inline_keyboard()
    )

@dp.callback_query(F.data.startswith("set_lang_"))
async def process_language_choice(callback: CallbackQuery):
    user_id = callback.from_user.id
    selected_lang = callback.data.split("_")[-1]

    database.set_user_lang(user_id, selected_lang)
    database.log_event(user_id, "lang_set", meta=selected_lang)

    await callback.message.delete()
    await callback.message.answer(
        text=MESSAGES[selected_lang]["lang_selected"] + "\n\n" + MESSAGES[selected_lang]["main_menu"],
        reply_markup=get_main_keyboard(selected_lang)
    )
    await callback.answer()

async def handle_schedule_request(message: Message, day_type: str):
    user_id = message.from_user.id
    lang = database.get_user_lang(user_id)

    if not check_antispam(user_id):
        database.log_event(user_id, "antispam_hit", meta=day_type)
        await message.answer(MESSAGES[lang]["wait_msg"])
        return

    credentials = database.get_user_credentials(user_id)
    if not credentials:
        await message.answer(MESSAGES[lang]["no_acc_to_delete"], reply_markup=get_auth_inline_keyboard(lang), parse_mode="Markdown")
        return

    msg_status = await message.answer("⏳")

    schedule = await asyncio.to_thread(
        parse_school_portal, credentials["login"], credentials["password"], day_type
    )

    try:
        await msg_status.delete()
    except Exception:
        pass

    day_word = MESSAGES[lang]["today_word"] if day_type == "today" else MESSAGES[lang]["tomorrow_word"]

    if schedule is None:
        database.log_event(user_id, "auth_fail", meta=day_type)
        await message.answer(MESSAGES[lang]["no_acc"], parse_mode="Markdown")
        return

    if schedule:
        database.log_event(user_id, f"schedule_{day_type}")
        schedule_message = "\n".join(
            f"⏰ *{item['time']}* {item['title']} (*{item['room']}*)"
            for item in schedule
        )
        await message.answer(
            MESSAGES[lang]["schedule_title"].format(day=day_word, lessons=schedule_message),
            parse_mode="Markdown"
        )
    else:
        database.log_event(user_id, "no_lessons", meta=day_type)
        await message.answer(MESSAGES[lang]["no_lessons"])

@dp.message(F.text.in_({"📅 Расписание на сегодня", "📅 Timetable for today"}))
async def cmd_today(message: Message):
    await handle_schedule_request(message, "today")

@dp.message(F.text.in_({"📅 Выбрать дату", "📅 Select date"}))
async def cmd_pick_date(message: Message):
    user_id = message.from_user.id
    lang = database.get_user_lang(user_id)
    database.log_event(user_id, "date_picker_opened")
    
    await message.answer(
        text=MESSAGES[lang]["pick_date_msg"],
        reply_markup=get_date_picker_inline_keyboard(lang)
    )

@dp.callback_query(F.data.startswith("sch_date_"))
async def process_callback_date(callback: CallbackQuery):
    user_id = callback.from_user.id
    lang = database.get_user_lang(user_id)
    selected_date = callback.data.replace("sch_date_", "")

    if not check_antispam(user_id):
        database.log_event(user_id, "antispam_hit", meta=selected_date)
        await callback.answer(MESSAGES[lang]["wait_msg"], show_alert=True)
        return

    credentials = database.get_user_credentials(user_id)
    if not credentials:
        await callback.message.answer(MESSAGES[lang]["no_acc_to_delete"], reply_markup=get_auth_inline_keyboard(lang), parse_mode="Markdown")
        await callback.answer()
        return

    status_text = "⏳ Загружаю расписание..." if lang == "ru" else "⏳ Loading timetable..."
    msg_status = await callback.message.answer(status_text)
    await callback.answer()

    schedule = await asyncio.to_thread(
        parse_school_portal, credentials["login"], credentials["password"], selected_date
    )

    try:
        await msg_status.delete()
    except Exception:
        pass

    try:
        dt = datetime.strptime(selected_date, "%Y-%m-%d")
        day_word = dt.strftime("%d.%m")
    except Exception:
        day_word = selected_date

    if schedule is None:
        database.log_event(user_id, "auth_fail", meta=selected_date)
        await callback.message.answer(MESSAGES[lang]["no_acc"], parse_mode="Markdown")
        return

    if schedule:
        database.log_event(user_id, f"schedule_custom_{selected_date}")
        schedule_message = "\n".join(
            f"⏰ *{item['time']}* {item['title']} (*{item['room']}*)"
            for item in schedule
        )
        await callback.message.answer(
            MESSAGES[lang]["schedule_title"].format(day=day_word, lessons=schedule_message),
            parse_mode="Markdown"
        )
    else:
        database.log_event(user_id, "no_lessons", meta=selected_date)
        await callback.message.answer(MESSAGES[lang]["no_lessons"])

@dp.message(F.text.in_({"🔄 Обновить данные", "🔄 Update credentials"}))
async def cmd_update(message: Message):
    user_id = message.from_user.id
    lang = database.get_user_lang(user_id)
    database.log_event(user_id, "update_credentials")
    await message.answer(MESSAGES[lang]["auth_req"], reply_markup=get_auth_inline_keyboard(lang))

@dp.message(F.text.in_({"🌐 Сменить язык / Change language"}))
async def cmd_change_lang(message: Message):
    database.log_event(message.from_user.id, "lang_change_open")
    await message.answer("Choose language / Выберите язык:", reply_markup=get_lang_inline_keyboard())

@dp.message(F.text.in_({"❌ Удалить аккаунт", "❌ Delete account"}))
async def cmd_delete(message: Message):
    user_id = message.from_user.id
    lang = database.get_user_lang(user_id)
    credentials = database.get_user_credentials(user_id)
    if not credentials:
        await message.answer(
            text=MESSAGES[lang]["no_acc_to_delete"], 
            reply_markup=get_auth_inline_keyboard(lang),
            parse_mode="Markdown"
        )
        return

    database.log_event(user_id, "account_deleted")
    database.delete_user_credentials(user_id)
    await message.answer(MESSAGES[lang]["deleted"], parse_mode="Markdown")

# ──────────────────────────── ADMIN COMMANDS ────────────────────────────

@dp.message(Command("stats"))
async def cmd_stats(message: Message):
    """Полная аналитика бота."""
    if message.from_user.id != ADMIN_ID:
        return

    import html

    s = database.get_stats()
    top = database.get_top_users(5)

    linked_pct = round(s["linked"] / s["total_users"] * 100) if s["total_users"] else 0

    langs_str = " | ".join(
        f"{lang.upper()}: {cnt}" for lang, cnt in s["langs"]
    ) or "—"

    tg_langs_str = ", ".join(
        f"{lang} ({cnt})" for lang, cnt in s["tg_langs"]
    ) or "—"

    if s["peak_hours"]:
        peak_str = "\n".join(
            f"  {i+1}. {h}:00 — {cnt} req" for i, (h, cnt) in enumerate(s["peak_hours"])
        )
    else:
        peak_str = "  —"

    top_lines = []
    medals = ["🥇", "🥈", "🥉", "4.", "5."]
    for i, u in enumerate(top):
        # Экранируем имена на случай, если там есть знаки < > или &
        name = html.escape(u["first_name"])
        if u["last_name"]:
            name += f" {html.escape(u['last_name'])}"
        
        if u["username"]:
            mention = f"(@{html.escape(u['username'])})"
        else:
            mention = f"(id: {u['tg_id']})"
            
        top_lines.append(f"  {medals[i]} {name} {mention} — {u['requests']} req")
    top_str = "\n".join(top_lines) or "  —"

    text = (
        f"📊 <b>Статистика</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n\n"
        f"👥 <b>Пользователи</b>\n"
        f"Всего: {s['total_users']} | Связали аккаунт: {s['linked']} ({linked_pct}%)\n"
        f"DAU: {s['dau']} | WAU: {s['wau']}\n"
        f"Новые за неделю: {s['new_7d']} | Неактивны 14д+: {s['inactive_14d']}\n\n"
        f"📅 <b>Запросы расписания</b>\n"
        f"Сегодня: {s['requests_today']} | Неделя: {s['requests_7d']} | За всё время: {s['total_requests']}\n"
        f"Самый загруженный день: {s['busiest_day']}\n\n"
        f"⏰ <b>Часы пик</b>\n{peak_str}\n\n"
        f"🌐 <b>Язык бота:</b> {langs_str}\n"
        f"📱 <b>Язык клиента Telegram:</b> {tg_langs_str}\n\n"
        f"⚠️ <b>Стабильность (7д)</b>\n"
        f"Ошибки авторизации: {s['auth_fails_7d']} | Антиспам: {s['antispam_7d']}\n"
        f"Нет уроков: {s['no_lessons_7d']} | Удаления (30д): {s['deleted_30d']}\n\n"
        f"🏆 <b>Топ-5 пользователей</b>\n{top_str}"
    )
    await message.answer(text, parse_mode="HTML")


@dp.message(Command("whois"))
async def cmd_whois(message: Message):
    """Профиль конкретного пользователя (Поиск по @username или ID)."""
    if message.from_user.id != ADMIN_ID:
        return

    parts = message.text.split()
    if len(parts) < 2:
        await message.answer("Введи юзернейм или айдишник. Пример: <code>/whois @username</code>", parse_mode="HTML")
        return

    import html
    target = parts[1]
    profile = database.get_user_profile(target)

    if not profile:
        await message.answer(f"❌ Пользователь <code>{html.escape(target)}</code> не найден в базе.", parse_mode="HTML")
        return

    name = html.escape(profile["first_name"] or "")
    if profile["last_name"]:
        name += f" {html.escape(profile['last_name'])}"
        
    username_str = f"@{html.escape(profile['username'])}" if profile["username"] else "<i>нет юзернейма</i>"
    linked_str = f"<code>{html.escape(profile['school_login'])}</code>" if profile["school_login"] else "❌ Не привязан"

    events_str = "\n".join(
        f"  <code>{html.escape(etype)}</code>: {cnt}" for etype, cnt in profile["event_counts"].items()
    ) or "  —"

    text = (
        f"👤 <b>Профиль Пользователя</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n\n"
        f"<b>Имя:</b> {name}\n"
        f"<b>Юзернейм:</b> {username_str}\n"
        f"<b>Айди:</b> <code>{profile['tg_id']}</code>\n"
        f"<b>Язык клиента:</b> {html.escape(profile['tg_lang'] or '—')}\n"
        f"<b>Язык бота:</b> {html.escape(profile['lang'])}\n\n"
        f"<b>Школьный логин:</b> {linked_str}\n\n"
        f"📅 <b>Первое использование:</b> {profile['first_seen']}\n"
        f"🕐 <b>Последнее использование:</b> {profile['last_seen']}\n\n"
        f"📊 <b>Сводка ивентов:</b>\n{events_str}"
    )
    await message.answer(text, parse_mode="HTML")


@dp.message(Command("bc"))
async def cmd_broadcast(message: Message):
    """
    Рассылает сообщение всем зарегистрированным пользователям.
    """
    if message.from_user.id != ADMIN_ID:
        return

    text = message.text.removeprefix("/bc").strip()
    if not text:
        await message.answer("Введи текст сообщения.")
        return

    user_ids = database.get_all_user_ids()
    sent = 0
    failed = 0

    status_msg = await message.answer(f"📤 Отправляю {len(user_ids)} пользователям...")

    for user_id in user_ids:
        try:
            await bot.send_message(user_id, text)
            sent += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            failed += 1
        await asyncio.sleep(0.05)

    await status_msg.edit_text(
        f"✅ Рассылка выполнена!\n"
        f"📨 Отправлено: {sent}\n"
        f"❌ Не удалось отправить (blocked/deleted): {failed}"
    )

def get_system_metrics() -> dict:
    uptime_sec = int(time.time() - BOT_START_TIME)
    uptime_str = str(timedelta(seconds=uptime_sec))
    
    cpu_usage = psutil.cpu_percent(interval=0.1)
    
    ram = psutil.virtual_memory()
    ram_used_gb = round(ram.used / (2**30), 2)
    ram_total_gb = round(ram.total / (2**30), 2)
    
    # Свободное место на диске в текущей директории
    _, _, free_space = shutil.disk_usage(".")
    disk_free_gb = free_space // (2**30)
    
    return {
        "uptime": uptime_str,
        "cpu": cpu_usage,
        "ram_p": ram.percent,
        "ram_u": ram_used_gb,
        "ram_t": ram_total_gb,
        "disk": disk_free_gb
    }

@dp.message(Command("status"))
async def cmd_sys_status(message: Message):
    """Статус системы."""
    if message.from_user.id != ADMIN_ID:
        return

    stats = get_system_metrics()
    
    cpu_segments = int(stats['cpu'] // 10)
    cpu_bar = "█" * cpu_segments + "░" * (10 - cpu_segments)
    
    ram_segments = int(stats['ram_p'] // 10)
    ram_bar = "█" * ram_segments + "░" * (10 - ram_segments)
    
    status_text = (
        "🖥️ <b>Статус Системы</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ <b>Аптайм:</b> <code>{stats['uptime']}</code>\n"
        f"🧠 <b>CPU:</b> <code>[{cpu_bar}] {stats['cpu']}%</code>\n"
        f"💾 <b>RAM:</b> <code>[{ram_bar}] {stats['ram_p']}%</code>\n"
        f"   <i>({stats['ram_u']}/{stats['ram_t']} GB)</i>\n"
        f"🗄️ <b>Диск:</b> <code>{stats['disk']} GB available</code>\n\n"
        "🟢 <i>Все системы в порядке</i>"
    )
    
    await message.answer(status_text, parse_mode="HTML")

if __name__ == "__main__":
    database.init_db()
    print("Bot started")
    asyncio.run(dp.start_polling(bot))