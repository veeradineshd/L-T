from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    app_env: str = "development"  # development | production | test
    database_url: str = "sqlite:///./storage/dev.db"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""  # backend only
    supabase_jwt_secret: str = ""  # only for legacy HS256 projects
    storage_backend: str = "local"  # local | supabase
    local_storage_dir: str = "./storage/objects"
    media_bucket: str = "originx-media"
    evidence_bucket: str = "originx-evidence"
    cors_origins: str = "http://localhost:5173"
    max_upload_mb: int = 100
    signed_url_seconds: int = 300
    rate_limit_per_minute: int = 120
    job_mode: str = "worker"  # worker (separate process) | inline (background thread)
    job_max_attempts: int = 3
    demo_mode: bool = False
    opa_url: str = ""
    opa_binary: str = "opa"
    policy_dir: str = "./policies"
    exiftool_path: str = "exiftool"
    generator_model_path: str = ""
    # Adapter paths. Only generator_model_path has an implemented adapter in this version; the others are
    # reserved so that configuration is explicit. A set path with no implemented adapter reports unavailable.
    segmentation_model_path: str = ""
    clip_model_path: str = ""
    dino_model_path: str = ""
    # Document AI-content analysis: both are required, and the adapter name must match a validated adapter
    # registered in code. A path alone never executes anything.
    document_adapter: str = ""
    document_model_path: str = ""
    evidence_signing_key: str = ""  # base64 of a 32-byte Ed25519 seed
    password_reset_redirect: str = ""

    def validate_production(self) -> None:
        if self.app_env != "production":
            return
        missing = [n for n in ("supabase_url", "supabase_anon_key", "supabase_service_role_key",
                               "evidence_signing_key") if not getattr(self, n)]
        if missing or self.demo_mode or self.storage_backend != "supabase" or self.database_url.startswith("sqlite"):
            raise RuntimeError(f"Unsafe production configuration (missing: {missing}; "
                               "demo_mode must be off; use Supabase storage and Postgres)")


@lru_cache
def get_settings() -> Settings:
    return Settings()
