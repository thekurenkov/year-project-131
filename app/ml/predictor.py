import pickle
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import cast

import pandas as pd
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]

from app.schemas.system import PredictionRequest

MODEL_PATH = (
    Path(__file__).resolve().parents[2] / "research/artifacts/churn_model.pickle"
)


@lru_cache(maxsize=1)
def load_model() -> tuple[Pipeline, str]:
    """Загружает один раз доверенный артефакт из репозитория."""
    artifact = MODEL_PATH.read_bytes()
    model = cast(Pipeline, pickle.loads(artifact))
    return model, f"telco-logreg-{sha256(artifact).hexdigest()[:12]}"


def predict_probability(payload: PredictionRequest) -> tuple[float, str, float]:
    model, version = load_model()
    features = pd.DataFrame([payload.model_dump()], columns=model.feature_names_in_)
    churn_index = list(model.classes_).index(1)
    started = perf_counter()
    probabilities = model.predict_proba(features)
    duration_ms = (perf_counter() - started) * 1000
    probability = float(probabilities[0, churn_index])
    return probability, version, duration_ms
