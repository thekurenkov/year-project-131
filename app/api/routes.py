from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.dependencies import CurrentUser, DbSession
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

router = APIRouter()


@router.get("/health", summary="Проверка доступности API")
async def check_health() -> HealthResponse:
    """Проверяет, что API отвечает. Не проверяет модель и базу данных."""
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
    raise NotImplementedError


@router.post("/forward", summary="Предсказать отток клиента")
async def predict_churn(
    payload: PredictionRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PredictionResponse:
    raise NotImplementedError


@router.get("/history", summary="Получить свою историю прогнозов")
async def list_history(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HistoryResponse:
    raise NotImplementedError


@router.delete("/history", summary="Удалить всю свою историю прогнозов")
async def delete_history(
    current_user: CurrentUser,
    db: DbSession,
) -> DeleteHistoryResponse:
    raise NotImplementedError


@router.get("/stats", summary="Получить статистику своих вызовов прогноза")
async def get_stats(
    current_user: CurrentUser,
    db: DbSession,
    window_hours: Annotated[int, Query(ge=1, le=168)] = 24,
) -> StatsResponse:
    raise NotImplementedError


@router.post(
    "/auth/register",
    summary="Зарегистрировать пользователя",
    status_code=status.HTTP_201_CREATED,
)
async def register_user(
    payload: RegisterRequest,
    db: DbSession,
) -> RegisterResponse:
    raise NotImplementedError
