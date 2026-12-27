from fastapi import FastAPI
from fastapi_canon import Composition, ErrorOptions, Feature
from fastapi_canon.integrations import Logging, Redaction

from .dependencies import ManagerProvider
from .routes import router

composition = Composition(
    service="hue-beatsync",
    features=[Feature(name="beatsync", routers=[router], providers=[ManagerProvider])],
    errors=ErrorOptions(
        include_validation_errors=False,
        include_http_exceptions=False,
        include_unhandled_errors=False,
    ),
    logging=Logging(
        format="console",
        stream="stderr",
        redaction=Redaction(
            keys=["HUE_APP_KEY", "HUE_CLIENT_KEY", "hue-application-key"]
        ),
    ),
)
app = composition.build(
    FastAPI(
        title="beatsync server",
        description="Start and stop a Hue entertainment BeatSync stream.",
    )
)
