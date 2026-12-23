from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Закрывает сессию после запроса, отменяя незакоммиченные изменения."""
    factory = cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)
    async with factory() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Проверяет JWT и возвращает пользователя по идентификатору sub."""
    raise NotImplementedError("Реализуй проверку JWT и поиск пользователя")


CurrentUser = Annotated[User, Depends(get_current_user)]
