from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Polymarket Copy Trading Intelligence System"
    app_env: str = "development"
    polycopy_env: str = "local"
    database_url: str = "sqlite:///./polycopy.db"
    sync_database_url: str = "sqlite:///./polycopy.db"
    seed_sample_data: bool = True
    telegram_bot_token: str | None = None
    telegram_allowed_chat_ids: str | None = None
    telegram_poll_timeout_seconds: int = 20
    telegram_alerts_enabled: bool = False
    telegram_alert_poll_interval_seconds: int = 60
    polymarket_ingestion_enabled: bool = False
    polymarket_gamma_base_url: str = "https://gamma-api.polymarket.com"
    polymarket_data_base_url: str = "https://data-api.polymarket.com"
    polymarket_clob_base_url: str = "https://clob.polymarket.com"
    polymarket_http_timeout_seconds: int = 15
    shadow_runner_enabled: bool = False
    shadow_runner_interval_seconds: int = 60
    shadow_runner_selection_interval_cycles: int = 1
    shadow_runner_snapshot_interval_cycles: int = 1
    shadow_runner_summary_notification_interval_minutes: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def telegram_allowed_chat_id_set(self) -> set[int]:
        if not self.telegram_allowed_chat_ids:
            return set()
        normalized = self.telegram_allowed_chat_ids.replace("\n", ",")
        values = [item.strip() for item in normalized.split(",") if item.strip()]
        return {int(item) for item in values}


@lru_cache
def get_settings() -> Settings:
    return Settings()
