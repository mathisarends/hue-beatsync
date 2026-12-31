from fastapi import FastAPI
from fastapi_canon import Application, ErrorOptions, Feature
from fastapi_canon.integrations.logging import Logging, Redaction

from .credentials import mask_hue_secrets
from .dependencies import ManagerProvider
from .routes import router

feature = Feature(
    name="beatsync",
    routers=[router],
    providers=[ManagerProvider],
    lifespan=mask_hue_secrets,
)

composition = Application(
    "hue-beatsync",
    features=[feature],
    errors=ErrorOptions(
        include_validation_errors=False,
        include_http_exceptions=False,
        include_unhandled_errors=False,
    ),
    integrations=[
        Logging(
            format="console",
            redaction=Redaction(
                keys=["HUE_APP_KEY", "HUE_CLIENT_KEY", "hue-application-key"]
            ),
        )
    ],
)
app = composition.build(
    FastAPI(
        title="beatsync server",
        description="Start and stop a Hue entertainment BeatSync stream.",
    )
)
