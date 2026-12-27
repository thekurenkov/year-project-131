# ruff: noqa: E402
# SECRET_KEY должен быть задан до импорта app.*, потому что Settings()
# читает его на уровне модуля (settings = Settings() при импорте app.config).
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-only-for-pytest")
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, delete
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.ml.predictor import load_model
from app.models.models import Prediction, User


@pytest.fixture(autouse=True)
def configure_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(
        "DATABASE_URL",
        os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://localhost/unused"),
    )
    monkeypatch.setenv(
        "MODEL_DIR",
        os.environ.get(
            "MODEL_DIR", str(Path(__file__).resolve().parents[2] / "research/artifacts")
        ),
    )
    load_model.cache_clear()
    yield
    load_model.cache_clear()


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Для тестов API задайте TEST_DATABASE_URL отдельной тестовой БД")
    with patch.dict(os.environ, {"DATABASE_URL": database_url}):
        command.upgrade(Config("alembic.ini"), "head")
    engine = create_engine(make_url(database_url).set(drivername="postgresql+psycopg"))
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def database(db_engine: Engine) -> Iterator[Session]:
    with Session(db_engine) as db:
        db.execute(delete(Prediction))
        db.execute(delete(User))
        db.add_all(
            [
                User(id=1, username="first", password_hash="unused-in-test"),
                User(id=2, username="second", password_hash="unused-in-test"),
            ]
        )
        db.commit()
        yield db
