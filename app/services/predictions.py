from datetime import UTC, date, datetime, time, timedelta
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


class PredictionUnavailable(Exception):
    """Модель не смогла выполнить предсказание."""


async def create_prediction(
    payload: PredictionRequest, user_id: int, db: AsyncSession
) -> PredictionResponse:
    try:
        result = await run_in_threadpool(predict_probability, payload)
    except Exception as exc:
        raise PredictionUnavailable from exc

    prediction = Prediction(
        prediction_id=uuid4(),
        user_id=user_id,
        inputs=payload.model_dump(),
        duration_ms=result.duration_ms,
        churn_probability=result.churn_probability,
        will_churn=result.will_churn,
        threshold=result.threshold,
        model_version=result.model_version,
        created_at=datetime.now(UTC),
    )
    db.add(prediction)
    await db.commit()
    return PredictionResponse(
        prediction_id=prediction.prediction_id,
        churn_probability=prediction.churn_probability,
        will_churn=prediction.will_churn,
        threshold=prediction.threshold,
        model_version=prediction.model_version,
        created_at=prediction.created_at,
    )


async def get_prediction_history(
    user_id: int,
    limit: int,
    offset: int,
    db: AsyncSession,
    *,
    will_churn: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> HistoryResponse:
    filters = [Prediction.user_id == user_id]
    if will_churn is not None:
        filters.append(Prediction.will_churn == will_churn)
    if date_from is not None:
        filters.append(
            Prediction.created_at >= datetime.combine(date_from, time.min, UTC)
        )
    if date_to is not None:
        filters.append(
            Prediction.created_at <= datetime.combine(date_to, time.max, UTC)
        )
    total = await db.scalar(
        select(func.count()).select_from(Prediction).where(*filters)
    )
    predictions = await db.scalars(
        select(Prediction)
        .where(*filters)
        .order_by(Prediction.created_at.desc(), Prediction.prediction_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return HistoryResponse(
        items=[
            HistoryItem(
                prediction_id=prediction.prediction_id,
                churn_probability=prediction.churn_probability,
                will_churn=prediction.will_churn,
                threshold=prediction.threshold,
                model_version=prediction.model_version,
                created_at=prediction.created_at,
                inputs=PredictionRequest.model_validate(prediction.inputs),
                duration_ms=prediction.duration_ms,
            )
            for prediction in predictions
        ],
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
