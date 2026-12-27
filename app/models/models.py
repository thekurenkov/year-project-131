from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint(
            "churn_probability BETWEEN 0 AND 1",
            name="ck_predictions_probability_range",
        ),
        CheckConstraint(
            "threshold BETWEEN 0 AND 1",
            name="ck_predictions_threshold_range",
        ),
        CheckConstraint("duration_ms >= 0", name="ck_predictions_duration"),
        Index(
            "ix_predictions_user_created_id",
            "user_id",
            "created_at",
            "prediction_id",
        ),
    )

    prediction_id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    inputs: Mapped[dict[str, str | int | float]] = mapped_column(JSON(), nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float(), nullable=False)
    churn_probability: Mapped[float] = mapped_column(Float(), nullable=False)
    threshold: Mapped[float] = mapped_column(Float(), nullable=False)
    will_churn: Mapped[bool] = mapped_column(nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
