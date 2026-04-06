from pydantic import BaseModel
from uuid import UUID
from typing import List, Optional, Dict, Any
from datetime import datetime

class ChatRequest(BaseModel):
    """Синхронный запрос чата"""
    query: str
    history_limit: int = 5  # Сколько последних сообщений использовать

class AsyncChatRequest(BaseModel):
    """Асинхронный запрос чата"""
    query: str
    history_limit: int = 5

class ChatResponse(BaseModel):
    """Ответ чата"""
    answer: str
    sources: List[Dict[str, Any]] = []  # Источники (документы, чанки)

class ChatHistoryMessage(BaseModel):
    """Сообщение в истории"""
    role: str  # "user" или "assistant"
    content: str
    timestamp: datetime

class ChatHistoryResponse(BaseModel):
    """История диалога"""
    messages: List[ChatHistoryMessage]

class TaskResponse(BaseModel):
    """Ответ с ID задачи"""
    task_id: str

class TaskStatusResponse(BaseModel):
    """Статус задачи"""
    task_id: str
    status: str  # "pending", "processing", "completed", "failed"
    result: Optional[ChatResponse] = None
    error: Optional[str] = None
