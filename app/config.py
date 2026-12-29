from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.example"), env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    telegram_admin_id: str = ""
    shopee_app_id: str = ""
    shopee_secret: str = ""
    meli_access_token: str = ""
    # Optional operator-provided official affiliate link pattern. No default.
    meli_affiliate_url_template: str = ""
    amazon_partner_tag: str = ""
    amazon_creator_credential_id: str = ""
    amazon_creator_credential_secret: str = ""
    amazon_creator_version: Literal["3.1", "3.2", "3.3"] = "3.1"
    amazon_marketplace: str = "www.amazon.com.br"
    # Legacy PA-API credentials are retained only for local config compatibility.
    amazon_access_key: str = ""
    amazon_secret_key: str = ""
    database_url: str = "sqlite:///./promobot.db"
    search_terms: str = "fone bluetooth,air fryer"
    poll_interval_min: int = Field(default=60, ge=1)
    active_start_hour: int = Field(default=8, ge=0, le=23)
    active_end_hour: int = Field(default=22, ge=0, le=24)
    min_offer_score: int = Field(default=65, ge=0, le=100)
    max_posts_per_day: int = Field(default=20, ge=0)
    disclosure_text: str = "📌 Link de afiliado: posso ganhar comissão."

    @property
    def terms(self) -> list[str]:
        return [term.strip() for term in self.search_terms.split(",") if term.strip()]

settings = Settings()
