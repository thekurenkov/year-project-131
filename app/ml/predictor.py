import os
import pickle
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import cast

import pandas as pd
from pydantic import BaseModel, Field
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]

from app.schemas.system import PredictionRequest


class ModelMetadata(BaseModel):
    model_version: str
    threshold: float = Field(ge=0, le=1)


@dataclass(frozen=True)
class InferenceResult:
    churn_probability: float
    will_churn: bool
    threshold: float
    model_version: str
    duration_ms: float


@lru_cache(maxsize=1)
def load_model() -> tuple[Pipeline, ModelMetadata]:
    """Загружает один раз модель и её настройки из каталога MODEL_DIR."""
    model_dir = os.environ.get("MODEL_DIR")
    if not model_dir:
        raise RuntimeError("Не задан MODEL_DIR")
    directory = Path(model_dir)
    metadata = ModelMetadata.model_validate_json(
        (directory / "metadata.json").read_text()
    )
    with (directory / "churn_model.pickle").open("rb") as artifact:
        model = cast(Pipeline, pickle.load(artifact))
    return model, metadata


def predict_probability(payload: PredictionRequest) -> InferenceResult:
    model, metadata = load_model()
    features = pd.DataFrame([payload.model_dump()], columns=model.feature_names_in_)
    churn_index = list(model.classes_).index(1)
    started = perf_counter()
    probabilities = model.predict_proba(features)
    duration_ms = (perf_counter() - started) * 1000
    probability = float(probabilities[0, churn_index])
    return InferenceResult(
        churn_probability=probability,
        will_churn=probability >= metadata.threshold,
        threshold=metadata.threshold,
        model_version=metadata.model_version,
        duration_ms=duration_ms,
    )
