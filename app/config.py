from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.example"), env_file_encoding="utf-8", extra="ignore")
    telegram_token: str = ""
    telegram_chat_id: str = ""
    telegram_admin_id: str = ""
    shopee_app_id: str = ""
    shopee_secret: str = ""
    meli_access_token: str = ""
    amazon_partner_tag: str = ""
    amazon_access_key: str = ""
    amazon_secret_key: str = ""
    database_url: str = "sqlite:///./promobot.db"
    search_terms: str = "fone bluetooth,air fryer"
    poll_interval_min: int = 60
    active_start_hour: int = 8
    active_end_hour: int = 22
    min_offer_score: int = 65
    max_posts_per_day: int = 20
    disclosure_text: str = "📌 Link de afiliado: posso ganhar comissão."

    @property
    def terms(self) -> list[str]:
        return [term.strip() for term in self.search_terms.split(",") if term.strip()]

settings = Settings()
