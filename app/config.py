import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Настройки приложения, читаются из переменных окружения."""

    def __init__(self) -> None:
        self.SECRET_KEY: str = os.environ.get(
            "SECRET_KEY", "dev-only-secret-key-please-change-in-production"
        )
        self.ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )


settings = Settings()