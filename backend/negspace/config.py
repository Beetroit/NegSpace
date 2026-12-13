"""Application configuration and strict invariant constants."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SubQ API
    subq_api_key: str = ""
    subq_base_url: str = "https://api.subq.ai/v1"
    savant_model: str = "subq-savant-1.4"
    snap_model: str = "subq-snap-1.3"

    # Context & Concurrency Guardrails
    savant_hard_context_limit: int = 4_194_304
    default_max_bundle_tokens: int = 3_650_000
    snap_hard_packet_cap: int = 180_000
    savant_default_max_tokens: int = 64_000
    savant_retry_max_tokens: int = 110_000
    savant_chunk_idle_timeout_s: float = 240.0
    savant_stream_wall_timeout_s: float = 1200.0
    snap_concurrency: int = 12
    savant_large_bundle_threshold_tokens: int = 200_000

    # Public VPS & Security Hardening
    negspace_public_mode: bool = False
    negspace_require_byok_in_public: bool = True
    negspace_trust_proxy: bool = False
    negspace_admin_token: str = ""
    negspace_cors_origins: str = "http://localhost:3000,https://negspace.ckellz.dev"
    negspace_allowed_local_roots: str = ""
    negspace_max_concurrent_audits_per_ip: int = Field(default=2, ge=1, le=20)
    negspace_max_global_audits: int = Field(default=4, ge=1, le=50)
    negspace_rate_limit_window_s: int = Field(default=60, ge=10, le=3600)
    negspace_rate_limit_max_requests: int = Field(default=6, ge=1, le=100)

    # Storage & Sandbox
    negspace_db_url: str = "sqlite+aiosqlite:///./data/negspace.db"
    negspace_data_dir: Path = Path("./data")
    negspace_snapshots_dir: Path = Path("./frontend/public/snapshots")
    negspace_sandbox_url: str = "http://localhost:8090"

    # NegSpaceBench Local ONNX Embeddings
    negspace_embed_model: str = "BAAI/bge-small-en-v1.5"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.negspace_cors_origins.split(",") if o.strip()]

    @property
    def allowed_local_roots_list(self) -> list[Path]:
        roots: list[Path] = []
        for raw in self.negspace_allowed_local_roots.split(","):
            cleaned = raw.strip()
            if cleaned:
                roots.append(Path(cleaned).expanduser().resolve())
        return roots

    @property
    def repos_dir(self) -> Path:
        return self.negspace_data_dir / "repos"


def get_settings() -> Settings:
    """Return a freshly loaded Settings instance."""
    return Settings()
