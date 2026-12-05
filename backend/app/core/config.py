from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Configuración centralizada cargada desde variables de entorno y .env."""

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ignav_api_key: str = Field(default="", description="API Key de Ignav")
    ignav_base_url: str = Field(
        default="https://ignav.com/api",
        description="URL base de la API de Ignav",
    )
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/flight_monitor",
        description="URL de conexión a PostgreSQL",
    )
    search_timezone: str = Field(
        default="America/Argentina/Cordoba",
        description="Zona horaria para el scheduler",
    )
    telegram_bot_token: str = Field(default="", description="Token del bot de Telegram")
    telegram_chat_id: str = Field(default="", description="Chat ID de destino en Telegram")


settings = Settings()
