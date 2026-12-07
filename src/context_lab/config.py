from pydantic_settings import BaseSettings
from pydantic import Field

UPSTREAM_URL = "http://localhost:11434/v1"


class Settings(BaseSettings):
    # OpenAI-compatible API base URL; override with the UPSTREAM_URL environment variable.
    upstream_url: str = Field(default=UPSTREAM_URL)
    # Compression toggle and parameters
    compress_enabled: bool = False
    compress_threshold: int = 800
    compress_model: str = "phi4-mini:latest"

    class Config:
        env_prefix = ""
        case_sensitive = False


settings = Settings()


def upstream_endpoint(path: str) -> str:
    """Build an upstream endpoint, accepting base URLs with or without a /v1 suffix."""
    base_url = settings.upstream_url.rstrip("/")
    endpoint_path = path.lstrip("/")
    if base_url.endswith("/v1"):
        return f"{base_url}/{endpoint_path}"
    return f"{base_url}/v1/{endpoint_path}"
