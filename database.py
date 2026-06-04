import sqlite3
import os
from cryptography.fernet import Fernet
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY_RAW = os.getenv("SECRET_KEY")
if not SECRET_KEY_RAW:
    raise ValueError("❌ Ошибка: В файле .env не найдена обязательная переменная SECRET_KEY!")

SECRET_KEY = SECRET_KEY_RAW.encode()
cipher = Fernet(SECRET_KEY)

DB_PATH = "users_data.db"


def init_db():
    """Создаёт все таблицы и индексы. Безопасно мигрирует существующую БД."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Расширенный профиль - всё что отдаёт Telegram при /start
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS registered_users (
            telegram_id   INTEGER PRIMARY KEY,
            first_name    TEXT,
            last_name     TEXT,
            username      TEXT,
            tg_lang       TEXT,
            first_seen    TEXT DEFAULT (datetime('now')),
            last_seen     TEXT DEFAULT (datetime('now'))
        )
    """)

    # Лог каждого взаимодействия с ботом
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER,
            event_type  TEXT,
            meta        TEXT DEFAULT '',
            created_at  TEXT DEFAULT (datetime('now'))
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_evt_type ON events(event_type)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_evt_user ON events(telegram_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_evt_date ON events(created_at)")

    # Привязанные школьные аккаунты
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS school_accounts (
            telegram_id               INTEGER PRIMARY KEY,
            username                  TEXT,
            school_login              TEXT,
            school_password_encrypted TEXT
        )
    """)

    # Языковые предпочтения
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            telegram_id INTEGER PRIMARY KEY,
            lang        TEXT DEFAULT 'en'
        )
    """)

    conn.commit()
    _migrate(cursor, conn)
    conn.close()


def _migrate(cursor, conn):
    """Добавляет новые колонки в существующие таблицы"""
    new_columns = [
        ("registered_users", "first_name", "TEXT"),
        ("registered_users", "last_name",  "TEXT"),
        ("registered_users", "username",   "TEXT"),
        ("registered_users", "tg_lang",    "TEXT"),
        ("registered_users", "first_seen", "TEXT DEFAULT (datetime('now'))"),
        ("registered_users", "last_seen",  "TEXT DEFAULT (datetime('now'))"),
    ]
    for table, column, col_type in new_columns:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Колонка уже есть — ок


# ──────────────────────────── USER REGISTRY ────────────────────────────

def register_user(tg_id: int, first_name: str = "", last_name: str = "",
                  username: str = "", tg_lang: str = ""):
    """
    Создаёт запись при первом /start или обновляет данные профиля.
    Telegram может менять username/имя — перезаписываем актуальное.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO registered_users
            (telegram_id, first_name, last_name, username, tg_lang, first_seen, last_seen)
        VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
        ON CONFLICT(telegram_id) DO UPDATE SET
            first_name = excluded.first_name,
            last_name  = excluded.last_name,
            username   = excluded.username,
            tg_lang    = excluded.tg_lang,
            last_seen  = datetime('now')
    """, (tg_id, first_name, last_name, username, tg_lang))
    conn.commit()
    conn.close()


def get_all_user_ids() -> list[int]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT telegram_id FROM registered_users")
    rows = cursor.fetchall()
    conn.close()
    return [row[0] for row in rows]


# ──────────────────────────── EVENT LOGGING ────────────────────────────

def log_event(tg_id: int, event_type: str, meta: str = ""):
    """
    Пишет событие в лог и обновляет last_seen.

    Типы событий:
      start                - /start
      schedule_today       - успешный запрос расписания на сегодня
      schedule_tomorrow    - успешный запрос расписания на завтра
      no_lessons           - расписание пусто (meta: today/tomorrow)
      auth_fail            - портал не пустил (неверные данные)
      antispam_hit         - пользователь попал под cooldown
      lang_set             - выбор языка (meta: ru/en)
      lang_change_open     - открыл меню смены языка
      update_credentials   - нажал кнопку обновить данные
      account_deleted      - удалил свой аккаунт
      account_linked       - успешно привязал школьный аккаунт (из server.py)
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO events (telegram_id, event_type, meta) VALUES (?, ?, ?)",
        (tg_id, event_type, meta)
    )
    cursor.execute(
        "UPDATE registered_users SET last_seen = datetime('now') WHERE telegram_id = ?",
        (tg_id,)
    )
    conn.commit()
    conn.close()


# ──────────────────────────── ANALYTICS ────────────────────────────

def get_stats() -> dict:
    """Собирает все метрики для команды /stats."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    s = {}

    # Пользователи
    cursor.execute("SELECT COUNT(*) FROM registered_users")
    s["total_users"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM school_accounts")
    s["linked"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM registered_users WHERE last_seen >= datetime('now', '-1 day')")
    s["dau"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM registered_users WHERE last_seen >= datetime('now', '-7 days')")
    s["wau"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM registered_users WHERE first_seen >= datetime('now', '-7 days')")
    s["new_7d"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM registered_users WHERE last_seen <= datetime('now', '-14 days')")
    s["inactive_14d"] = cursor.fetchone()[0]

    # Запросы расписания
    cursor.execute("SELECT COUNT(*) FROM events WHERE event_type IN ('schedule_today', 'schedule_tomorrow')")
    s["total_requests"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM events
        WHERE event_type IN ('schedule_today', 'schedule_tomorrow')
        AND created_at >= datetime('now', 'start of day')
    """)
    s["requests_today"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM events
        WHERE event_type IN ('schedule_today', 'schedule_tomorrow')
        AND created_at >= datetime('now', '-7 days')
    """)
    s["requests_7d"] = cursor.fetchone()[0]

    # Пиковые часы (топ-3)
    cursor.execute("""
        SELECT strftime('%H', created_at) AS hour, COUNT(*) AS cnt
        FROM events
        WHERE event_type IN ('schedule_today', 'schedule_tomorrow')
        GROUP BY hour ORDER BY cnt DESC LIMIT 3
    """)
    s["peak_hours"] = cursor.fetchall()  # [('07', 45), ('18', 23)]

    # Самый активный день недели
    cursor.execute("""
        SELECT CASE strftime('%w', created_at)
            WHEN '0' THEN 'Sunday'   WHEN '1' THEN 'Monday'
            WHEN '2' THEN 'Tuesday'  WHEN '3' THEN 'Wednesday'
            WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday'
            WHEN '6' THEN 'Saturday' END AS day,
            COUNT(*) AS cnt
        FROM events
        WHERE event_type IN ('schedule_today', 'schedule_tomorrow')
        GROUP BY strftime('%w', created_at)
        ORDER BY cnt DESC LIMIT 1
    """)
    row = cursor.fetchone()
    s["busiest_day"] = f"{row[0]} ({row[1]} req)" if row else "—"

    # Языки интерфейса бота
    cursor.execute("SELECT lang, COUNT(*) AS cnt FROM user_preferences GROUP BY lang ORDER BY cnt DESC")
    s["langs"] = cursor.fetchall()

    # Telegram client language (системный язык телефона пользователя)
    cursor.execute("""
        SELECT tg_lang, COUNT(*) AS cnt
        FROM registered_users WHERE tg_lang != '' AND tg_lang IS NOT NULL
        GROUP BY tg_lang ORDER BY cnt DESC LIMIT 5
    """)
    s["tg_langs"] = cursor.fetchall()

    # Здоровье / ошибки
    cursor.execute("""
        SELECT COUNT(*) FROM events WHERE event_type = 'auth_fail'
        AND created_at >= datetime('now', '-7 days')
    """)
    s["auth_fails_7d"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM events WHERE event_type = 'antispam_hit'
        AND created_at >= datetime('now', '-7 days')
    """)
    s["antispam_7d"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM events WHERE event_type = 'no_lessons'
        AND created_at >= datetime('now', '-7 days')
    """)
    s["no_lessons_7d"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM events WHERE event_type = 'account_deleted'
        AND created_at >= datetime('now', '-30 days')
    """)
    s["deleted_30d"] = cursor.fetchone()[0]

    conn.close()
    return s


def get_top_users(limit: int = 5) -> list[dict]:
    """Топ пользователей по количеству запросов расписания за всё время."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT r.telegram_id, r.first_name, r.last_name, r.username, COUNT(e.id) AS req_count
        FROM registered_users r
        LEFT JOIN events e ON r.telegram_id = e.telegram_id
            AND e.event_type IN ('schedule_today', 'schedule_tomorrow')
        GROUP BY r.telegram_id
        ORDER BY req_count DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "tg_id":      r[0],
            "first_name": r[1] or "Unknown",
            "last_name":  r[2] or "",
            "username":   r[3],
            "requests":   r[4],
        }
        for r in rows
    ]


def get_user_profile(username_or_id: str | int) -> dict | None:
    """Полный профиль конкретного пользователя."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if str(username_or_id).isdigit():
        cursor.execute("SELECT * FROM registered_users WHERE telegram_id = ?", (int(username_or_id),))
    else:
        username = str(username_or_id).lstrip('@')
        cursor.execute("SELECT * FROM registered_users WHERE username LIKE ?", (username,))

    user = cursor.fetchone()
    if not user:
        conn.close()
        return None

    tg_id = user[0]

    cursor.execute("""
        SELECT event_type, COUNT(*) FROM events
        WHERE telegram_id = ? GROUP BY event_type ORDER BY COUNT(*) DESC
    """, (tg_id,))
    event_counts = dict(cursor.fetchall())

    cursor.execute("SELECT lang FROM user_preferences WHERE telegram_id = ?", (tg_id,))
    lang_row = cursor.fetchone()

    cursor.execute("SELECT school_login FROM school_accounts WHERE telegram_id = ?", (tg_id,))
    acc_row = cursor.fetchone()

    conn.close()
    return {
        "tg_id":        user[0],
        "first_name":   user[1],
        "last_name":    user[2],
        "username":     user[3],
        "tg_lang":      user[4],
        "first_seen":   user[5],
        "last_seen":    user[6],
        "lang":         lang_row[0] if lang_row else "—",
        "school_login": acc_row[0] if acc_row else None,
        "event_counts": event_counts,
    }


# ──────────────────────────── LANGUAGE ────────────────────────────

def set_user_lang(tg_id: int, lang: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO user_preferences (telegram_id, lang) VALUES (?, ?)
    """, (tg_id, lang))
    conn.commit()
    conn.close()


def get_user_lang(tg_id: int) -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT lang FROM user_preferences WHERE telegram_id = ?", (tg_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else "en"


# ──────────────────────────── SCHOOL CREDENTIALS ────────────────────────────

def save_user_credentials(tg_id: int, username: str, login: str, password: str):
    encrypted_password = cipher.encrypt(password.encode()).decode()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO school_accounts
            (telegram_id, username, school_login, school_password_encrypted)
        VALUES (?, ?, ?, ?)
    """, (tg_id, username, login, encrypted_password))
    conn.commit()
    conn.close()


def get_user_credentials(tg_id: int) -> dict | None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT school_login, school_password_encrypted FROM school_accounts WHERE telegram_id = ?",
        (tg_id,)
    )
    row = cursor.fetchone()
    conn.close()
    if row:
        login, encrypted_password = row
        try:
            decrypted_password = cipher.decrypt(encrypted_password.encode()).decode()
            return {"login": login, "password": decrypted_password}
        except Exception:
            return None
    return None


def delete_user_credentials(tg_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM school_accounts WHERE telegram_id = ?", (tg_id,))
    conn.commit()
    conn.close()