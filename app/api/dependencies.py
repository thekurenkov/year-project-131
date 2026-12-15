from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


async def get_db() -> AsyncIterator[AsyncSession]:
    """Выдаёт сессию БД на время запроса."""
    # Заглушка: заменить на async with session_factory() as session: yield session.
    raise NotImplementedError("Подключи фабрику сессий SQLAlchemy")
    yield  # делает функцию асинхронным генератором до реализации


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Проверяет JWT и возвращает пользователя по идентификатору из sub."""
    raise NotImplementedError("Реализуй проверку JWT и поиск пользователя")


CurrentUser = Annotated[User, Depends(get_current_user)]
