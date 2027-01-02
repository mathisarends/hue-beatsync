from fastapi_canon.integrations.settings import Settings
from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict


class HueSettings(Settings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    hue_bridge_ip: str | None = Field(
        default=None,
        description="IP address of the Hue bridge, needed to list areas and stream",
    )
    hue_app_key: SecretStr | None = Field(
        default=None,
        description="Application key from `hueify setup`, needed with the bridge IP",
    )
    hue_client_key: SecretStr | None = Field(
        default=None,
        description="Client key from `hueify setup`, needed to stream to the lights",
    )
