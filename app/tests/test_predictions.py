import json
import os
import shutil
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Header
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.main import app
from app.ml.predictor import InferenceResult, load_model
from app.models.models import Prediction, User
from app.schemas.system import PredictionRequest


@pytest.fixture
def payload() -> PredictionRequest:
    return PredictionRequest(
        gender="Female",
        SeniorCitizen=0,
        Partner="Yes",
        Dependents="No",
        tenure=12,
        PhoneService="Yes",
        MultipleLines="No",
        InternetService="DSL",
        OnlineSecurity="Yes",
        OnlineBackup="No",
        DeviceProtection="No",
        TechSupport="Yes",
        StreamingTV="No",
        StreamingMovies="No",
        Contract="One year",
        PaperlessBilling="Yes",
        PaymentMethod="Mailed check",
        MonthlyCharges=55.0,
        TotalCharges=660.0,
    )


@pytest.fixture
def client(database: Session) -> Iterator[TestClient]:
    async def user_override(
        user_id: Annotated[int, Header(alias="X-Test-User")] = 1,
    ) -> User:
        return User(id=user_id, username="test", password_hash="unused-in-test")

    app.dependency_overrides[get_current_user] = user_override
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_forward_saves_model_prediction(
    client: TestClient,
    payload: PredictionRequest,
    database: Session,
) -> None:
    model, metadata = load_model()
    assert set(model.feature_names_in_) == set(PredictionRequest.model_fields)

    response = client.post("/forward", json=payload.model_dump())
    assert response.status_code == 200
    prediction = response.json()
    assert 0 <= prediction["churn_probability"] <= 1
    assert prediction["will_churn"] == (
        prediction["churn_probability"] >= metadata.threshold
    )
    assert prediction["threshold"] == metadata.threshold
    assert prediction["model_version"] == metadata.model_version
    assert datetime.fromisoformat(prediction["created_at"]).tzinfo is not None

    saved = database.scalars(select(Prediction)).one()
    assert str(saved.prediction_id) == prediction["prediction_id"]
    assert saved.user_id == 1
    assert saved.churn_probability == prediction["churn_probability"]
    assert saved.inputs == payload.model_dump()
    stats = client.get("/stats").json()
    assert stats["calls"] == 1
    assert stats["p50_ms"] == stats["p95_ms"] == stats["p99_ms"]
    assert stats["p50_ms"] == saved.duration_ms
    assert saved.duration_ms >= 0


def test_forward_model_error_is_not_saved(
    client: TestClient,
    payload: PredictionRequest,
    monkeypatch: pytest.MonkeyPatch,
    database: Session,
) -> None:
    def fail_model(payload: PredictionRequest) -> InferenceResult:
        raise RuntimeError("synthetic model failure")

    monkeypatch.setattr("app.services.predictions.predict_probability", fail_model)
    response = client.post("/forward", json=payload.model_dump())
    assert response.status_code == 503
    assert "synthetic model failure" not in response.text
    assert client.get("/stats").json()["calls"] == 0
    assert client.get("/history").json()["total"] == 0
    assert database.scalars(select(Prediction)).all() == []


def test_model_directory_supplies_threshold_and_version(
    client: TestClient,
    payload: PredictionRequest,
    database: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shutil.copyfile(
        Path(os.environ["MODEL_DIR"]) / "churn_model.pickle",
        tmp_path / "churn_model.pickle",
    )
    (tmp_path / "metadata.json").write_text(
        json.dumps({"model_version": "test-release-v2", "threshold": 0.1})
    )
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))

    response = client.post("/forward", json=payload.model_dump())
    assert response.status_code == 200
    prediction = response.json()
    assert prediction["threshold"] == 0.1
    assert prediction["will_churn"] is True
    assert prediction["model_version"] == "test-release-v2"
    saved = database.scalars(select(Prediction)).one()
    assert saved.threshold == 0.1
    assert saved.will_churn is True
    assert saved.model_version == "test-release-v2"


def test_model_directory_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_DIR")
    with pytest.raises(RuntimeError, match="MODEL_DIR"):
        load_model()


def test_stats_window_user_isolation_and_quantiles(
    client: TestClient, database: Session, payload: PredictionRequest
) -> None:
    assert client.get("/stats").json() == {
        "window_hours": 24,
        "calls": 0,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
    }
    now = datetime.now(UTC)

    database.add_all(
        Prediction(
            user_id=user_id,
            inputs=payload.model_dump(),
            duration_ms=duration,
            churn_probability=0.2,
            threshold=0.5,
            will_churn=False,
            model_version="test",
            created_at=now - timedelta(hours=age),
        )
        for user_id, duration, age in [
            (1, 10, 0.5),
            (1, 30, 0.5),
            (1, 100, 25),
            (2, 999, 0.5),
        ]
    )
    database.commit()
    response = client.get("/stats?window_hours=1")
    assert response.status_code == 200
    assert response.json() == {
        "window_hours": 1,
        "calls": 2,
        "p50_ms": 20.0,
        "p95_ms": 29.0,
        "p99_ms": 29.8,
    }
    assert client.get("/stats?window_hours=48").json()["calls"] == 3


def test_history_pagination_and_deletion(
    client: TestClient, payload: PredictionRequest
) -> None:
    prediction_ids = []
    for tenure in range(3):
        request = payload.model_copy(update={"tenure": tenure})
        response = client.post("/forward", json=request.model_dump())
        assert response.status_code == 200
        prediction_ids.append(response.json()["prediction_id"])
    other_user = {"X-Test-User": "2"}
    assert (
        client.post(
            "/forward", json=payload.model_dump(), headers=other_user
        ).status_code
        == 200
    )

    page = client.get("/history?limit=2&offset=0").json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 0)
    assert [item["prediction_id"] for item in page["items"]] == prediction_ids[::-1][:2]
    assert page["items"][0]["inputs"]["tenure"] == 2
    assert page["items"][0]["duration_ms"] >= 0
    next_page = client.get("/history?limit=2&offset=2").json()
    assert [item["prediction_id"] for item in next_page["items"]] == prediction_ids[:1]
    assert client.get("/history?offset=3").json()["items"] == []

    assert client.delete("/history").json() == {"deleted_count": 3}
    assert client.get("/history").json()["total"] == 0
    assert client.get("/stats").json() == {
        "window_hours": 24,
        "calls": 0,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
    }
    assert client.get("/history", headers=other_user).json()["total"] == 1
    assert client.get("/stats", headers=other_user).json()["calls"] == 1
    assert client.delete("/history").json() == {"deleted_count": 0}


def test_invalid_requests_are_not_counted(
    client: TestClient, payload: PredictionRequest
) -> None:
    invalid = payload.model_dump()
    invalid["MonthlyCharges"] = -1
    assert client.post("/forward", json=invalid).status_code == 422
    assert client.post("/forward", json={}).status_code == 422
    assert client.get("/stats?window_hours=0").status_code == 422
    assert client.get("/stats?window_hours=169").status_code == 422
    assert client.get("/history?limit=0").status_code == 422
    assert client.get("/history?offset=-1").status_code == 422
    assert client.get("/stats").json()["calls"] == 0


def test_endpoints_require_bearer_token(
    client: TestClient, payload: PredictionRequest
) -> None:
    del app.dependency_overrides[get_current_user]
    assert client.post("/forward", json=payload.model_dump()).status_code == 401
    assert client.get("/stats").status_code == 401
    assert client.get("/history").status_code == 401
    assert client.delete("/history").status_code == 401


@pytest.fixture
def history_records(database: Session, payload: PredictionRequest) -> list[Prediction]:
    records = [
        Prediction(
            user_id=user_id,
            inputs=payload.model_dump(),
            duration_ms=1,
            churn_probability=0.8 if will_churn else 0.2,
            threshold=0.5,
            will_churn=will_churn,
            model_version="test",
            created_at=datetime.fromisoformat(created_at),
        )
        for user_id, will_churn, created_at in [
            (1, True, "2026-12-01T23:59:59.999999+00:00"),
            (1, False, "2026-12-02T00:00:00+00:00"),
            (1, True, "2026-12-02T12:00:00+00:00"),
            (1, True, "2026-12-02T23:59:59.999999+00:00"),
            (1, False, "2026-12-03T00:00:00+00:00"),
            (2, True, "2026-12-02T12:00:00+00:00"),
        ]
    ]
    database.add_all(records)
    database.commit()
    return records


@pytest.mark.parametrize(
    ("query", "indices"),
    [
        ("", [4, 3, 2, 1, 0]),
        ("will_churn=true", [3, 2, 0]),
        ("will_churn=false", [4, 1]),
        ("date_from=2026-12-02", [4, 3, 2, 1]),
        ("date_to=2026-12-02", [3, 2, 1, 0]),
        ("date_from=2026-12-02&date_to=2026-12-02", [3, 2, 1]),
        ("will_churn=false&date_from=2026-12-02&date_to=2026-12-02", [1]),
        ("date_from=2026-12-04", []),
        ("date_to=9999-12-31", [4, 3, 2, 1, 0]),
    ],
)
def test_history_filters(
    client: TestClient,
    history_records: list[Prediction],
    query: str,
    indices: list[int],
) -> None:
    response = client.get(f"/history?{query}")
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == len(indices)
    assert [item["prediction_id"] for item in page["items"]] == [
        str(history_records[index].prediction_id) for index in indices
    ]


def test_history_filters_before_pagination(
    client: TestClient, history_records: list[Prediction]
) -> None:
    query = "will_churn=true&date_from=2026-12-02&date_to=2026-12-02&limit=1"
    page = client.get(f"/history?{query}&offset=1").json()
    assert (page["total"], page["limit"], page["offset"]) == (2, 1, 1)
    assert [item["prediction_id"] for item in page["items"]] == [
        str(history_records[2].prediction_id)
    ]
    empty_page = client.get(f"/history?{query}&offset=2").json()
    assert empty_page["total"] == 2
    assert empty_page["items"] == []
    other = client.get(f"/history?{query}", headers={"X-Test-User": "2"}).json()
    assert other["total"] == 1
    assert other["items"][0]["prediction_id"] == str(history_records[5].prediction_id)


@pytest.mark.parametrize(
    "query",
    [
        "will_churn=invalid",
        "date_from=invalid",
        "date_to=2026-02-30",
        "date_from=2026-12-03&date_to=2026-12-02",
    ],
)
def test_invalid_history_filters(client: TestClient, query: str) -> None:
    assert client.get(f"/history?{query}").status_code == 422


def test_history_filters_will_churn(
    client: TestClient, payload: PredictionRequest
) -> None:
    low = payload.model_copy(update={"MonthlyCharges": 10.0})
    high = payload.model_copy(update={"MonthlyCharges": 200.0})
    low_resp = client.post("/forward", json=low.model_dump()).json()
    high_resp = client.post("/forward", json=high.model_dump()).json()

    churned = client.get("/history?will_churn=true").json()
    not_churned = client.get("/history?will_churn=false").json()

    assert churned["total"] == (1 if low_resp["will_churn"] else 0) + (
        1 if high_resp["will_churn"] else 0
    )
    for item in churned["items"]:
        assert item["will_churn"] is True
    for item in not_churned["items"]:
        assert item["will_churn"] is False


def test_history_filters_by_date(
    client: TestClient, payload: PredictionRequest, database: Session
) -> None:
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    database.add_all(
        Prediction(
            user_id=1,
            inputs=payload.model_dump(),
            duration_ms=10.0,
            churn_probability=0.2,
            threshold=0.5,
            will_churn=False,
            model_version="test",
            created_at=now - timedelta(days=3),
        ),
        Prediction(
            user_id=1,
            inputs=payload.model_dump(),
            duration_ms=10.0,
            churn_probability=0.8,
            threshold=0.5,
            will_churn=True,
            model_version="test",
            created_at=now - timedelta(days=1),
        ),
    )
    database.commit()
    today = now.date().isoformat()
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    response = client.get(f"/history?date_from={yesterday}&date_to={today}")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["will_churn"] is True


def test_history_date_from_after_date_to_returns_422(
    client: TestClient,
) -> None:
    response = client.get("/history?date_from=2026-01-02&date_to=2026-01-01")
    assert response.status_code == 422
