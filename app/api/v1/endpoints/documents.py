"""Document management endpoints."""

import logging
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.core.database import get_db
from app.models.user import User
from app.models.document import Document, DocumentStatus
from app.schemas.document import (
    DocumentResponse,
    DocumentUploadResponse,
    DocumentStatusResponse,
)
from app.api.deps import get_current_user
from app.workers.tasks import process_document_task
from app.services.qdrant_service import qdrant_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    summary="Upload document for processing",
)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentUploadResponse:
    """
    Upload a document for RAG processing.

    Args:
        file: Uploaded file
        current_user: Current authenticated user
        db: Database session

    Returns:
        DocumentUploadResponse: Task ID and document info
    """
    # Validate file type
    allowed_extensions = {"pdf", "docx", "txt", "md"}
    file_extension = file.filename.split(".")[-1].lower()

    if file_extension not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}",
        )

    # Read file content
    content = await file.read()

    # Create document record
    new_document = Document(
        user_id=current_user.id,
        filename=file.filename,
        file_type=file_extension,
        file_size=len(content),
        status=DocumentStatus.PENDING,
    )

    db.add(new_document)
    await db.commit()
    await db.refresh(new_document)

    # Queue processing task
    task = await process_document_task.kiq(
        document_id=str(new_document.id),
        user_id=str(current_user.id),
        filename=file.filename,
        file_content=content.hex(),  # Convert bytes to hex string for queue
    )

    logger.info(f"Document {new_document.id} queued for processing with task {task.job_id}")

    return DocumentUploadResponse(
        task_id=task.job_id,
        document_id=new_document.id,
        status=new_document.status,
    )


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusResponse,
    summary="Get document processing status",
)
async def get_document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentStatusResponse:
    """
    Get document processing status.

    Args:
        document_id: Document ID
        current_user: Current authenticated user
        db: Database session

    Returns:
        DocumentStatusResponse: Document status
    """
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    # Get points count from Qdrant if completed
    points_count = None
    if document.status == DocumentStatus.COMPLETED:
        points_count = await qdrant_service.get_document_points_count(
            current_user.id, document_id
        )

    return DocumentStatusResponse(
        document_id=document.id,
        status=document.status,
        error_message=document.error_message,
        points_count=points_count,
    )


@router.get(
    "/",
    response_model=List[DocumentResponse],
    summary="List user documents",
)
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    skip: int = 0,
    limit: int = 100,
) -> List[DocumentResponse]:
    """
    List all documents for current user.

    Args:
        current_user: Current authenticated user
        db: Database session
        skip: Number of records to skip
        limit: Maximum number of records to return

    Returns:
        List[DocumentResponse]: List of user documents
    """
    result = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    documents = result.scalars().all()

    return [DocumentResponse.model_validate(doc) for doc in documents]


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete document",
)
async def delete_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete document and its vectors from Qdrant.

    Args:
        document_id: Document ID
        current_user: Current authenticated user
        db: Database session
    """
    # Get document
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    # Delete vectors from Qdrant
    try:
        deleted_count = await qdrant_service.delete_document_points(
            current_user.id, document_id
        )
        logger.info(f"Deleted {deleted_count} vectors for document {document_id}")
    except Exception as e:
        logger.error(f"Error deleting vectors from Qdrant: {e}")
        # Continue with database deletion even if Qdrant fails

    # Delete from database
    await db.execute(delete(Document).where(Document.id == document_id))
    await db.commit()

    logger.info(f"Document {document_id} deleted by user {current_user.id}")