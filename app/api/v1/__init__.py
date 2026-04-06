from fastapi import APIRouter
from app.api.v1.endpoints import auth, documents, chat, telegram

api_router = APIRouter()

# Подключаем все эндпоинты
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(telegram.router, prefix="/telegram", tags=["telegram"])