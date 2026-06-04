import os
import hmac
import hashlib
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

import database
# Импортируем экземпляр aiogram-бота и словарь сообщений прямо из bot.py
from bot import bot, MESSAGES

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

app = FastAPI(title="ISS Parser Web Server")

# Настройки CORS (если фронтенд стучится с другого домена/порта)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SaveCredentialsRequest(BaseModel):
    tg_data: dict
    school_login: str
    school_password: str

def verify_telegram_auth(auth_data: dict, bot_token: str) -> bool:
    """Проверка валидности хэша авторизации Telegram Widget API."""
    if "hash" not in auth_data:
        return False
    
    check_hash = auth_data["hash"]
    
    # Собираем строку для проверки из отсортированных ключей (кроме самого hash)
    data_check_list = []
    for key, value in sorted(auth_data.items()):
        if key != "hash" and value is not None:
            data_check_list.append(f"{key}={value}")
            
    data_check_string = "\n".join(data_check_list)
    
    # Вычисляем секретный ключ на основе токена бота
    secret_key = hashlib.sha256(bot_token.encode()).digest()
    hmac_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    
    return hmac_hash == check_hash

@app.post("/save-credentials")
async def save_credentials(data: SaveCredentialsRequest):
    tg_user = data.tg_data.copy()

    # Валидация хэша Телеграма, чтобы никто сторонний не заспамил роут
    if not verify_telegram_auth(tg_user, BOT_TOKEN):
        raise HTTPException(
            status_code=400,
            detail="Валидация данных Telegram провалена. Неавторизованный запрос."
        )

    tg_id = data.tg_data.get("id")
    username = data.tg_data.get("username", "Unknown")

    try:
        # 1. Сохраняем учетные данные в базу данных
        database.save_user_credentials(
            tg_id=int(tg_id),
            username=username,
            login=data.school_login,
            password=data.school_password
        )
        database.log_event(int(tg_id), "account_linked")
        print(f"Учетные данные пользователя {username} ({tg_id}) зашифрованы и сохранены.")

        # 2. Полностью безопасный блок отправки сообщения в Телеграм
        try:
            # Пытаемся взять язык, сохраненный пользователем в боте
            if hasattr(database, 'get_user_lang'):
                user_lang = database.get_user_lang(int(tg_id)) or "ru"
            else:
                user_lang = "ru"

            # Подтягиваем текст из словаря bot.py (с фолбеком на всякий случай)
            if user_lang in MESSAGES and "auth_success" in MESSAGES[user_lang]:
                success_text = MESSAGES[user_lang]["auth_success"]
            else:
                success_text = "🎉 <b>Авторизация успешна!</b>\n\nВаш школьный аккаунт успешно привязан к боту."

            # Прямая асинхронная отправка сообщения через aiogram-клиент
            await bot.send_message(
                chat_id=int(tg_id),
                text=success_text,
                parse_mode="HTML"
            )
        except Exception as tg_err:
            # Если возникнут проблемы с Телеграмом или ключами локализации, сервер не упадет
            print(f"⚠️ Предупреждение: Ошибка при отправке уведомления в ТГ: {tg_err}")

        return {"status": "success", "message": "Credentials secured successfully"}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка базы данных: {str(e)}")

@app.get("/")
async def root():
    return {"status": "running", "service": "ISS Webhook Server"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.py:app", host="0.0.0.0", port=8000, reload=True)