from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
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
from app.services.predictions import (
    PredictionUnavailable,
    create_prediction,
    delete_prediction_history,
    get_prediction_history,
    get_prediction_stats,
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
) -> HistoryResponse:
    """Возвращает страницу успешных прогнозов: сначала самые новые."""
    return await get_prediction_history(current_user.id, limit, offset, db)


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
    raise NotImplementedError
