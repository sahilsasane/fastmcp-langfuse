"""
Centralized settings for the FastMCP + Langfuse demo.

Every setting maps to an env var with the ``LANGFUSE_`` prefix.  For example,
the field ``distributed_tracing`` reads ``LANGFUSE_DISTRIBUTED_TRACING``.

The Langfuse SDK *also* reads ``LANGFUSE_PUBLIC_KEY``, ``LANGFUSE_SECRET_KEY``,
``LANGFUSE_BASE_URL``, and ``LANGFUSE_SAMPLE_RATE`` natively, so including
them here gives us validation and a single source of truth without any
duplication.

This file demonstrates how to bridge **pydantic-settings** with the library's
``LangfuseConfig`` dataclass.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

from fastmcp_langfuse import LangfuseConfig


class LangfuseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="LANGFUSE_",
        env_file_encoding="utf-8",
    )

    # ── Langfuse credentials ──────────────────────────────────────
    public_key: str = ""
    secret_key: str = ""
    base_url: str = "https://cloud.langfuse.com"

    # ── Feature toggles ──────────────────────────────────────────
    distributed_tracing: bool = True
    session_tracking: bool = True
    prompt_management: bool = False
    cost_tracking: bool = True
    user_feedback: bool = True
    trace_urls: bool = True

    # ── Configuration knobs ───────────────────────────────────────
    sample_rate: float = 1.0
    environment: str = "development"
    release: str = ""
    service_name: str = "fastmcp-v3-demo"

    def to_langfuse_config(self) -> LangfuseConfig:
        """Convert pydantic-settings to the library's config dataclass."""
        return LangfuseConfig(
            environment=self.environment,
            release=self.release,
            session_tracking=self.session_tracking,
            trace_urls=self.trace_urls,
            base_url=self.base_url,
        )


# Singleton -- import this from anywhere
settings = LangfuseSettings()
