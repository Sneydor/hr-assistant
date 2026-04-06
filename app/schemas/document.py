from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional
from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentCreate(BaseModel):
    """Схема для создания документа"""
    filename: str
    file_type: str
    file_size: int


class DocumentResponse(BaseModel):
    """Схема ответа с документом"""
    id: UUID
    user_id: UUID
    filename: str
    file_type: str
    file_size: int
    status: DocumentStatus
    error_message: Optional[str] = None
    qdrant_points_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentUploadResponse(BaseModel):
    """Ответ на загрузку документа"""
    task_id: str
    document_id: UUID
    status: DocumentStatus


class DocumentStatusResponse(BaseModel):
    """Статус обработки документа"""
    document_id: UUID
    status: DocumentStatus
    error_message: Optional[str] = None
    points_count: Optional[int] = None