from pydantic import BaseModel, EmailStr
from typing import Optional

class Token(BaseModel):
    """Схема токенов"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class TokenPayload(BaseModel):
    """Схема payload токена"""
    sub: Optional[str] = None
    exp: Optional[int] = None
    type: Optional[str] = None

class TelegramCodeRequest(BaseModel):
    """Запрос кода для Telegram"""
    telegram_id: int

class TelegramCodeVerify(BaseModel):
    """Проверка кода Telegram"""
    code: str
    email: Optional[EmailStr] = None  # Для привязки к существующему аккаунту