from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.ml.predictor import predict_probability
from app.models.models import Prediction
from app.schemas.system import (
    DeleteHistoryResponse,
    HistoryItem,
    HistoryResponse,
    PredictionRequest,
    PredictionResponse,
    StatsResponse,
)

THRESHOLD = 0.5


class PredictionUnavailable(Exception):
    """Модель не смогла выполнить предсказание."""


async def create_prediction(
    payload: PredictionRequest, user_id: int, db: AsyncSession
) -> PredictionResponse:
    try:
        probability, model_version, duration_ms = await run_in_threadpool(
            predict_probability, payload
        )
        response = PredictionResponse(
            prediction_id=uuid4(),
            churn_probability=probability,
            will_churn=probability >= THRESHOLD,
            threshold=THRESHOLD,
            model_version=model_version,
            created_at=datetime.now(UTC),
        )
    except Exception as exc:
        raise PredictionUnavailable from exc

    db.add(
        Prediction(
            user_id=user_id,
            inputs=payload.model_dump(),
            duration_ms=duration_ms,
            **response.model_dump(),
        )
    )
    await db.commit()
    return response


async def get_prediction_history(
    user_id: int, limit: int, offset: int, db: AsyncSession
) -> HistoryResponse:
    total = await db.scalar(
        select(func.count())
        .select_from(Prediction)
        .where(Prediction.user_id == user_id)
    )
    predictions = await db.scalars(
        select(Prediction)
        .where(Prediction.user_id == user_id)
        .order_by(Prediction.created_at.desc(), Prediction.prediction_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return HistoryResponse(
        items=[HistoryItem.model_validate(prediction) for prediction in predictions],
        limit=limit,
        offset=offset,
        total=total or 0,
    )


async def delete_prediction_history(
    user_id: int, db: AsyncSession
) -> DeleteHistoryResponse:
    connection = await db.connection()
    result = await connection.execute(
        delete(Prediction).where(Prediction.user_id == user_id)
    )
    await db.commit()
    return DeleteHistoryResponse(deleted_count=result.rowcount)


async def get_prediction_stats(
    user_id: int, window_hours: int, db: AsyncSession
) -> StatsResponse:
    now = datetime.now(UTC)
    result = await db.execute(
        select(
            func.count().label("calls"),
            func.percentile_cont(0.5)
            .within_group(Prediction.duration_ms)
            .label("p50_ms"),
            func.percentile_cont(0.95)
            .within_group(Prediction.duration_ms)
            .label("p95_ms"),
            func.percentile_cont(0.99)
            .within_group(Prediction.duration_ms)
            .label("p99_ms"),
        ).where(
            Prediction.user_id == user_id,
            Prediction.created_at >= now - timedelta(hours=window_hours),
            Prediction.created_at <= now,
        )
    )
    stats = result.one()
    return StatsResponse(
        window_hours=window_hours,
        calls=stats.calls,
        p50_ms=stats.p50_ms,
        p95_ms=stats.p95_ms,
        p99_ms=stats.p99_ms,
    )
