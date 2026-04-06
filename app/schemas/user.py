from pydantic import BaseModel, EmailStr
from uuid import UUID
from datetime import datetime
from typing import Optional


class UserBase(BaseModel):
    """Базовая схема пользователя"""
    email: EmailStr
    full_name: str


class UserCreate(UserBase):
    """Схема для создания пользователя"""
    password: str


class UserResponse(UserBase):
    """Схема для ответа с данными пользователя"""
    id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserInDB(UserResponse):
    """Схема пользователя в БД"""
    hashed_password: str
    telegram_id: Optional[int] = None