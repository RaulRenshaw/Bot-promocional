from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # .env.example is a template; loading it after .env would let its blank
    # values override real local settings with pydantic-settings precedence.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    telegram_admin_id: str = ""
    manual_post_api_key: str = ""
    admin_api_key: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_recipient: str = ""
    whatsapp_template_name: str = ""
    whatsapp_template_language: str = "pt_BR"
    whatsapp_recipient_opted_in: bool = False
    meta_api_version: str = "v27.0"
    instagram_access_token: str = ""
    instagram_user_id: str = ""
    instagram_posting_enabled: bool = True
    # Telegram channel promoted in every Instagram caption / story.
    instagram_channel_url: str = "https://t.me/ofertasDoVoid"
    # Instagram feed: only top-scoring offers, capped per day.
    instagram_feed_enabled: bool = True
    instagram_feed_min_score: int = Field(default=72, ge=0, le=100)
    instagram_feed_max_posts_per_day: int = Field(default=2, ge=0)
    # Instagram Stories: every approved offer, capped per day.
    instagram_story_enabled: bool = True
    instagram_story_max_posts_per_day: int = Field(default=10, ge=0)
    # Scheduled Instagram feed posts promoting the Telegram channel (no offers).
    instagram_promo_enabled: bool = False
    instagram_promo_times: str = "12:00"
    instagram_promo_grace_minutes: int = Field(default=30, ge=0)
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
    min_post_interval_seconds: int = Field(default=30, ge=0)
    min_republication_interval_hours: int = Field(default=168, ge=0)
    min_price_drop_percent: float = Field(default=10, ge=0, le=100)
    pre_publish_max_price_increase_percent: float = Field(default=0, ge=0, le=100)
    max_posts_per_channel_per_day: int = Field(default=0, ge=0)
    max_price_age_hours: int = Field(default=24, ge=1, le=720)
    score_weight_price_competitiveness: int = Field(default=30, ge=0, le=100)
    score_weight_price_history: int = Field(default=25, ge=0, le=100)
    score_weight_relevance: int = Field(default=15, ge=0, le=100)
    score_weight_data_quality: int = Field(default=10, ge=0, le=100)
    score_weight_availability: int = Field(default=10, ge=0, le=100)
    score_weight_publication_history: int = Field(default=10, ge=0, le=100)
    disclosure_text: str = "📌 Link de afiliado: posso ganhar comissão."
    # Attribution per channel through the store's own affiliate program.
    shopee_subids_enabled: bool = True
    amazon_subtag_enabled: bool = True
    # Own click redirect (/r/{token}). Requires a public HTTPS base URL to work in production.
    tracking_redirect_enabled: bool = False
    public_base_url: str = ""
    tracking_ip_salt: str = "promobot-click-salt"
    # Append the best active matching coupon to captions when one exists.
    coupon_auto_attach: bool = True

    @model_validator(mode="after")
    def validate_score_weights(self) -> "Settings":
        weights = (
            self.score_weight_price_competitiveness
            + self.score_weight_price_history
            + self.score_weight_relevance
            + self.score_weight_data_quality
            + self.score_weight_availability
            + self.score_weight_publication_history
        )
        if weights != 100:
            raise ValueError("Oferta scoring weights must sum to 100")
        return self

    @model_validator(mode="after")
    def validate_production_auth(self) -> "Settings":
        if self.app_env == "production" and not self.admin_api_key:
            raise ValueError("ADMIN_API_KEY is required in production")
        return self

    @property
    def terms(self) -> list[str]:
        return [term.strip() for term in self.search_terms.split(",") if term.strip()]

settings = Settings()
