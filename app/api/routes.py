import logging
from asyncio import timeout
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import CurrentUser, DbSession
from app.config import settings
from app.models.models import User
from app.schemas.system import (
    DeleteHistoryResponse,
    HealthResponse,
    HistoryResponse,
    InfoResponse,
    PredictionRequest,
    PredictionResponse,
    RegisterRequest,
    RegisterResponse,
    StatsResponse,
    TokenResponse,
)
from app.services.auth import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.services.predictions import (
    PredictionUnavailable,
    create_prediction,
    delete_prediction_history,
    get_prediction_history,
    get_prediction_stats,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/health",
    summary="Проверка доступности API",
    response_model=HealthResponse,
    responses={503: {"description": "Database unavailable"}},
)
async def check_health(db: DbSession) -> HealthResponse:
    """Проверяет, что API отвечает. Не проверяет модель и базу данных."""
    try:
        async with timeout(2):
            await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return HealthResponse(status="ok")


@router.get("/info", summary="Информация о сервисе")
async def get_info() -> InfoResponse:
    """Описывает назначение сервиса и модель для предсказаний."""
    return InfoResponse(
        name="Customer Churn API",
        description="Сервис предсказания оттока клиентов телеком-оператора.",
        model="Логистическая регрессия с предобработкой в scikit-learn Pipeline",
    )


@router.post("/auth/token", summary="Получить токен доступа")
async def issue_token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> TokenResponse:
    """Проверяет логин/пароль и выдаёт JWT."""
    result = await db.execute(select(User).where(User.username == form.username))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(form.password, user.password_hash):
        logger.warning("Неудачная попытка входа: username=%s", form.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверное имя пользователя или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=str(user.id))
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post(
    "/forward",
    summary="Предсказать отток клиента",
    responses={
        503: {"description": "Модель недоступна или не смогла выполнить прогноз"}
    },
)
async def predict_churn(
    payload: PredictionRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PredictionResponse:
    """Выполняет прогноз и сохраняет результат для текущего пользователя."""
    try:
        return await create_prediction(payload, current_user.id, db)
    except PredictionUnavailable as exc:
        logger.exception(
            "Модель недоступна при обработке запроса пользователя id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Модель недоступна или не смогла выполнить прогноз",
        ) from exc


@router.get("/history", summary="Получить свою историю прогнозов")
async def list_history(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    will_churn: Annotated[bool | None, Query(description="Прогноз оттока")] = None,
    date_from: Annotated[
        date | None, Query(description="Первая дата, включительно (UTC)")
    ] = None,
    date_to: Annotated[
        date | None, Query(description="Последняя дата, включительно (UTC)")
    ] = None,
) -> HistoryResponse:
    """Возвращает страницу успешных прогнозов: сначала самые новые."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=422, detail="date_from must not be after date_to"
        )
    return await get_prediction_history(
        current_user.id,
        limit,
        offset,
        db,
        will_churn=will_churn,
        date_from=date_from,
        date_to=date_to,
    )


@router.delete("/history", summary="Удалить всю свою историю прогнозов")
async def delete_history(
    current_user: CurrentUser,
    db: DbSession,
) -> DeleteHistoryResponse:
    """Удаляет входы и прогнозы пользователя, обнуляя статистику его вызовов."""
    return await delete_prediction_history(current_user.id, db)


@router.get("/stats", summary="Получить статистику своих вызовов прогноза")
async def get_stats(
    current_user: CurrentUser,
    db: DbSession,
    window_hours: Annotated[int, Query(ge=1, le=168)] = 24,
) -> StatsResponse:
    """Считает успешные вызовы и квантили времени применения модели по истории."""
    return await get_prediction_stats(current_user.id, window_hours, db)


@router.post(
    "/auth/register",
    summary="Зарегистрировать пользователя",
    status_code=status.HTTP_201_CREATED,
)
async def register_user(
    payload: RegisterRequest,
    db: DbSession,
) -> RegisterResponse:
    """Создаёт пользователя, если имя ещё не занято."""
    existing = await db.execute(select(User).where(User.username == payload.username))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким именем уже существует",
        )

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password.get_secret_value()),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    logger.info(
        "Зарегистрирован пользователь: id=%s username=%s", user.id, user.username
    )
    return RegisterResponse(id=user.id, username=user.username)
