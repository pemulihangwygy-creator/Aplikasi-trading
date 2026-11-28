from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AetherQuant Terminal"
    ENVIRONMENT: str = "development"
    API_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite+aiosqlite:///./data/aetherquant.db"
    DATA_DIR: Path = Path("./data")

    JWT_SECRET: str = "aetherquant-dev-jwt-secret-change-in-production-64bytes-minimum"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7

    VAULT_MASTER_KEY: str = ""

    ALLOW_LOCAL_AUTO_LOGIN: bool = True
    DEFAULT_PAPER_BALANCE_USD: float = 100_000.0

    MARKET_FEED_MODE: Literal["auto", "ccxt", "simulated"] = "auto"
    DEFAULT_PUBLIC_EXCHANGE: str = "binance"

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    DISCORD_WEBHOOK_URL: str = ""

    PAPER_MAKER_FEE_BPS: float = 4.0   # 0.04%
    PAPER_TAKER_FEE_BPS: float = 8.0   # 0.08%
    PAPER_SLIPPAGE_BPS: float = 2.0    # 0.02%


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
