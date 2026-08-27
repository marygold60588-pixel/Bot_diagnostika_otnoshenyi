from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    bot_token: str = Field(alias="BOT_TOKEN")
    admin_ids: str = Field(default="", alias="ADMIN_IDS")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/bot.db",
        alias="DATABASE_URL",
    )

    practicum_price: int = Field(default=3900, alias="PRACTICUM_PRICE")
    discount_max: int = Field(default=400, alias="DISCOUNT_MAX")
    price_floor: int = Field(default=3500, alias="PRICE_FLOOR")

    prodamus_shop_id: str = Field(default="", alias="PRODAMUS_SHOP_ID")
    prodamus_secret: str = Field(default="", alias="PRODAMUS_SECRET")
    prodamus_payment_url: str = Field(default="", alias="PRODAMUS_PAYMENT_URL")
    prodamus_webhook_secret: str = Field(default="", alias="PRODAMUS_WEBHOOK_SECRET")
    prodamus_success_url: str = Field(default="", alias="PRODAMUS_SUCCESS_URL")
    prodamus_fail_url: str = Field(default="", alias="PRODAMUS_FAIL_URL")

    privacy_url: str = Field(default="https://example.com/privacy", alias="PRIVACY_URL")
    therapy_url: str = Field(default="https://example.com/therapy", alias="THERAPY_URL")

    @property
    def admin_id_list(self) -> list[int]:
        if not self.admin_ids.strip():
            return []
        return [int(item.strip()) for item in self.admin_ids.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
