import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Настройки приложения, читаются из переменных окружения."""

    def __init__(self) -> None:
        secret_key = os.environ.get("SECRET_KEY")
        if not secret_key:
            raise RuntimeError(
                "Не задан SECRET_KEY. Сгенерируй его командой: "
                "uv run python -c \"import secrets; print(secrets.token_urlsafe(32))\" "
                "и добавь в .env"
            )
        self.SECRET_KEY: str = secret_key
        self.ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )


settings = Settings()
