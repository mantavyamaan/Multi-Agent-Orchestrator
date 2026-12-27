"""Runtime configuration — production-grade (report §5.11).

Uses pydantic-settings for:
  - Type coercion and validation of all env-var settings
  - Clear startup errors when required values are missing or invalid
  - No silent acceptance of nonsensical values (e.g. max_steps=0)
"""

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Settings reads .env by itself, but the provider libraries look for keys such as
# OPENAI_API_KEY in the process environment, so .env has to be loaded there too.
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Execution mode
    agent_mode: str = Field(default="mock", alias="AGENT_MODE")
    router_model_name: str = Field(default="gpt-4o-mini", alias="ROUTER_MODEL_NAME")
    worker_model_name: str = Field(default="gpt-4o", alias="WORKER_MODEL_NAME")
    model_provider: str = Field(default="openai", alias="MODEL_PROVIDER")

    # Independent termination mechanisms (§5.11). The plan itself can't loop: ExecutionPlan
    # refuses cycles, and every task runs at most once.
    max_steps: int = Field(default=12, alias="MAX_STEPS")    # most tasks one run may start
    max_errors: int = Field(default=3, alias="MAX_ERRORS")   # failed tasks before a run stops
    run_timeout_seconds: int = Field(default=180, alias="RUN_TIMEOUT_SECONDS")

    # The only folder that workers may read and write files in
    workspace_dir: str = Field(default="workspace", alias="WORKSPACE_DIR")

    # API limits
    rate_limit: str = Field(default="5/minute", alias="RATE_LIMIT")

    @field_validator("max_steps", "max_errors", "run_timeout_seconds")
    @classmethod
    def must_be_positive(cls, v: int, info) -> int:
        if v <= 0:
            raise ValueError(f"{info.field_name} must be a positive integer, got {v}")
        return v

    @field_validator("agent_mode")
    @classmethod
    def valid_mode(cls, v: str) -> str:
        if v not in ("mock", "live"):
            raise ValueError(f"AGENT_MODE must be 'mock' or 'live', got '{v}'")
        return v

    @property
    def mode(self) -> str:
        """Alias for backward compatibility with existing code."""
        return self.agent_mode


settings = Settings()
