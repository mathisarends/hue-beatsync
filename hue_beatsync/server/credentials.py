from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi_canon.integrations.settings import Settings
from pydantic import SecretStr


class HueSecrets(Settings, env_file=".env", env_file_encoding="utf-8", extra="ignore"):
    hue_app_key: SecretStr | None = None
    hue_client_key: SecretStr | None = None


@asynccontextmanager
async def mask_hue_secrets() -> AsyncGenerator[None]:
    HueSecrets()
    yield
