import asyncio
import os

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.base import Base
import app.models.models  # Регистрирует модели в Base.metadata


async def main() -> None:
    if not Base.metadata.tables:
        raise RuntimeError(
            "SQLAlchemy не увидел ни одной таблицы. Проверь, что модели "
            "импортируются и наследуются от Base из app.db.base."
        )

    url = URL.create(
        "postgresql+asyncpg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host="db",
        port=5432,
        database=os.environ["POSTGRES_DB"],
    )
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print("Таблицы приложения готовы.", flush=True)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
