import os
import time
import hmac
import hashlib
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from dotenv import load_dotenv
import database

load_dotenv()

app = FastAPI()
templates = Jinja2Templates(directory="templates")

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("❌ Ошибка: В файле .env отсутствует BOT_TOKEN")

# Максимальный возраст данных авторизации Telegram
AUTH_DATE_MAX_AGE_SEC = 86400  # 24 часа

class SaveCredentialsRequest(BaseModel):
    tg_data: dict  # Данные от Telegram Login Widget
    school_login: str
    school_password: str

def verify_telegram_auth(auth_data: dict, bot_token: str) -> bool:
    """
    Проверяет подпись данных Telegram Login Widget по официальному алгоритму.
    Также проверяет auth_date — защита от replay-атак (данные живут 24ч).
    """
    if "hash" not in auth_data:
        return False

    # Данные не должны быть старше 24 часов
    auth_date = auth_data.get("auth_date")
    if not auth_date or time.time() - int(auth_date) > AUTH_DATE_MAX_AGE_SEC:
        return False

    data_copy = auth_data.copy()
    tg_hash = data_copy.pop("hash")

    # Строим строку проверки: отсортированные пары key=value
    data_check_string = "\n".join([f"{k}={v}" for k, v in sorted(data_copy.items())])

    # Секретный ключ для виджета - SHA256 от токена бота
    secret_key = hashlib.sha256(bot_token.encode()).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    return calculated_hash == tg_hash

@app.get("/", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.post("/save-credentials")
async def save_credentials(data: SaveCredentialsRequest):
    tg_user = data.tg_data.copy()

    if not verify_telegram_auth(tg_user, BOT_TOKEN):
        raise HTTPException(
            status_code=400,
            detail="Валидация данных Telegram провалена. Неавторизованный запрос."
        )

    tg_id = data.tg_data.get("id")
    username = data.tg_data.get("username", "Unknown")

    try:
        database.save_user_credentials(
            tg_id=int(tg_id),
            username=username,
            login=data.school_login,
            password=data.school_password
        )
        # Логируем успешную привязку аккаунта
        database.log_event(int(tg_id), "account_linked")
        print(f"Учетные данные пользователя {username} ({tg_id}) зашифрованы и сохранены.")
        return {"status": "success", "message": "Credentials secured successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка базы данных: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)