import pytest

from hue_beatsync.server.main import app


def test_application_exposes_the_documented_routes() -> None:
    schema = app.openapi()

    assert schema["info"] == {
        "title": "beatsync server",
        "description": "Start and stop a Hue entertainment BeatSync stream.",
        "version": "0.1.0",
    }
    assert {
        (method, path): operation["operationId"]
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
    } == {
        ("get", "/areas"): "list_areas",
        ("get", "/defaults"): "get_defaults",
        ("put", "/defaults"): "set_defaults",
        ("get", "/devices"): "list_devices",
        ("post", "/start"): "start_sync",
        ("get", "/status"): "get_status",
        ("post", "/stop"): "stop_sync",
    }


@pytest.mark.parametrize(
    ("method", "path", "status", "problems"),
    [
        ("get", "/areas", "503", ["DiscoveryUnavailableProblem"]),
        ("get", "/devices", "503", ["DiscoveryUnavailableProblem"]),
        (
            "post",
            "/start",
            "409",
            ["SyncAlreadyRunningProblem", "SyncStartFailedProblem"],
        ),
        ("post", "/start", "422", ["AreaRequiredProblem"]),
        ("post", "/stop", "409", ["SyncNotRunningProblem"]),
    ],
)
def test_errors_document_their_problems(
    method: str, path: str, status: str, problems: list[str]
) -> None:
    response = app.openapi()["paths"][path][method]["responses"][status]
    schema = response["content"]["application/problem+json"]["schema"]

    assert [variant["$ref"] for variant in schema.get("oneOf", [schema])] == [
        f"#/components/schemas/{name}" for name in problems
    ]


@pytest.mark.parametrize(("method", "path"), [("post", "/start"), ("put", "/defaults")])
def test_invalid_settings_document_the_fastapi_validation_error(
    method: str, path: str
) -> None:
    schema = app.openapi()
    response = schema["paths"][path][method]["responses"]["422"]

    assert response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/HTTPValidationError"
    }
    assert "HTTPValidationError" in schema["components"]["schemas"]
