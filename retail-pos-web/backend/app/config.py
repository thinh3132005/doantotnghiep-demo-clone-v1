from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./retail_pos.db"
    jwt_secret: str = "retail-pos-datn-super-secret-key-change-in-production"
    jwt_expire_hours: int = 24
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    store_name: str = "RetailPro Mart - Chi nhánh Trung tâm"
    store_address: str = "128 Nguyễn Trãi, Thanh Xuân, Hà Nội"
    store_phone: str = "024 3888 9999"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_name: str = "RetailPro POS"
    sialite_sync_url: str = "http://127.0.0.1:8001/api/admin/sync-store-account/"
    sialite_sync_secret: str = "sialite-shared-webhook-2026"
    warehouse_bindings: dict[int, tuple[str, str]] = {}
    warehouse_api_url: str = "http://127.0.0.1:8020"
    warehouse_sync_user: str = "demo_admin"
    warehouse_sync_password: str = "Demo@2026"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
