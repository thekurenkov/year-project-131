import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@asynccontextmanager
async def database_lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger = logging.getLogger(__name__)
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Не задан DATABASE_URL")

    engine = create_async_engine(database_url)
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    logger.info("База данных подключена")
    try:
        yield
    finally:
        await engine.dispose()
        logger.info("Соединение с базой данных закрыто")