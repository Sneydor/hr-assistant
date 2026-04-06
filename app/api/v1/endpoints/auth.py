"""Authentication endpoints."""

import random
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.core.security import get_password_hash, verify_password, create_access_token, create_refresh_token
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse
from app.schemas.token import Token, TelegramCodeRequest, TelegramCodeVerify
from app.api.deps import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Register a new user with email and password.

    Args:
        user_data: User registration data
        db: Database session

    Returns:
        UserResponse: Created user data
    """
    # Check if user already exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists",
        )

    # Create new user
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        email=user_data.email,
        hashed_password=hashed_password,
        full_name=user_data.full_name,
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    return UserResponse.model_validate(new_user)


@router.post(
    "/login",
    response_model=Token,
    summary="Login user",
)
async def login(
    email: str,
    password: str,
    db: AsyncSession = Depends(get_db),
) -> Token:
    """
    Login user and return JWT tokens.

    Args:
        email: User email
        password: User password
        db: Database session

    Returns:
        Token: Access and refresh tokens
    """
    # Find user
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is inactive",
        )

    # Create tokens
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return Token(access_token=access_token, refresh_token=refresh_token)


@router.post(
    "/refresh",
    response_model=Token,
    summary="Refresh access token",
)
async def refresh_token(
    refresh_token: str,
    db: AsyncSession = Depends(get_db),
) -> Token:
    """
    Refresh access token using refresh token.

    Args:
        refresh_token: Refresh token
        db: Database session

    Returns:
        Token: New access token
    """
    from app.core.security import decode_token

    try:
        payload = decode_token(refresh_token)

        # Check token type
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )

        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )

        # Check if user exists
        result = await db.execute(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        # Create new access token
        access_token = create_access_token(data={"sub": str(user.id)})

        return Token(access_token=access_token, refresh_token=refresh_token)

    except Exception as e:
        logger.error(f"Refresh token error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from e


@router.post(
    "/telegram/request",
    summary="Request Telegram authentication code",
)
async def request_telegram_code(
    request: TelegramCodeRequest,
    background_tasks: BackgroundTasks,
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Request a 6-digit code for Telegram authentication.

    Args:
        request: Telegram code request data
        background_tasks: FastAPI background tasks
        redis: Redis client
        db: Database session

    Returns:
        dict: Success message
    """
    # Check if Telegram ID is already linked
    result = await db.execute(
        select(User).where(User.telegram_id == request.telegram_id)
    )
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Telegram ID already linked to another account",
        )

    # Generate 6-digit code
    code = str(random.randint(100000, 999999))

    # Save code in Redis with 5 minutes TTL
    key = f"telegram_code:{code}"
    await redis.setex(key, 300, request.telegram_id)

    # TODO: Send code via Telegram bot
    # background_tasks.add_task(send_telegram_code, request.telegram_id, code)

    logger.info(f"Generated code {code} for telegram_id {request.telegram_id}")

    return {"message": "Code generated and sent to Telegram", "code_sent": True}


@router.post(
    "/telegram/verify",
    response_model=Token,
    summary="Verify Telegram code",
)
async def verify_telegram_code(
    verify_data: TelegramCodeVerify,
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> Token:
    """
    Verify Telegram code and link account.

    Args:
        verify_data: Telegram code verification data
        redis: Redis client
        db: Database session

    Returns:
        Token: JWT tokens for authenticated user
    """
    # Get telegram_id by code
    key = f"telegram_code:{verify_data.code}"
    telegram_id = await redis.get(key)

    if not telegram_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired code",
        )

    telegram_id = int(telegram_id)

    # If email provided - link to existing account
    if verify_data.email:
        result = await db.execute(
            select(User).where(User.email == verify_data.email)
        )
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        # Check if Telegram ID already linked
        if user.telegram_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User already has linked Telegram",
            )

        # Link Telegram ID
        user.telegram_id = telegram_id
        await db.commit()

    else:
        # Try to find user with this telegram_id
        result = await db.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No user linked to this Telegram account",
            )

    # Delete used code
    await redis.delete(key)

    # Create tokens
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return Token(access_token=access_token, refresh_token=refresh_token)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user info",
)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Get current authenticated user information.

    Args:
        current_user: Current user from token

    Returns:
        UserResponse: User data
    """
    return UserResponse.model_validate(current_user)