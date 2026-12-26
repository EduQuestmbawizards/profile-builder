from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_env: str = "development"
    frontend_url: str = "http://localhost:3000"
    backend_cors_origins: str = "http://localhost:3000"

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    database_url: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""

    consent_token_ttl_hours: int = 48
    consent_resend_cooldown_seconds: int = 60
    consent_resend_hourly_limit: int = 5
    signup_rate_limit_window_seconds: int = 60
    signup_rate_limit_max_requests: int = 10

    llm_provider: str = "gemini"
    research_approach: str = "tavily"  # grounded | tavily
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_strong_model: str = ""
    gemini_embedding_model: str = ""
    openai_api_key: str = ""
    openai_model: str = ""
    openai_embedding_model: str = ""
    tavily_api_key: str = ""
    firecrawl_api_key: str = ""
    search_timeout_seconds: int = 20
    per_page_timeout_seconds: int = 20
    research_max_workers: int = 6
    research_max_urls_per_section: int = 5
    max_research_per_section: int = 4
    research_max_pages_per_run: int = 25
    daily_search_call_limit: int = 200
    dev_api_mode: str = "off"  # live | record | replay | off
    dev_recordings_dir: str = ".dev_recordings"
    max_tavily_calls_per_run: int = 60
    max_firecrawl_calls_per_run: int = 80
    max_llm_calls_per_run: int = 150
    llm_timeout_seconds: int = 45
    full_report_timeout_seconds: int = 600
    report_rate_limit_cooldown_seconds: int = 30
    report_rate_limit_hourly_max: int = 5
    ask_ai_rate_limit_window_seconds: int = 60
    ask_ai_rate_limit_max_requests: int = 10

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_development(self) -> bool:
        return self.app_env.strip().lower() == "development"

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email)

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.backend_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
