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
    ("method", "path", "status"),
    [
        ("get", "/areas", "503"),
        ("get", "/devices", "503"),
        ("post", "/start", "409"),
        ("post", "/stop", "409"),
    ],
)
def test_errors_document_the_json_detail(method: str, path: str, status: str) -> None:
    response = app.openapi()["paths"][path][method]["responses"][status]

    assert response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorDetail"
    }


def test_start_documents_both_forms_of_validation_failure() -> None:
    schema = app.openapi()
    response = schema["paths"]["/start"]["post"]["responses"]["422"]
    variants = response["content"]["application/json"]["schema"]["anyOf"]

    assert {variant["$ref"] for variant in variants} == {
        "#/components/schemas/ErrorDetail",
        "#/components/schemas/HTTPValidationError",
    }
    assert "HTTPValidationError" in schema["components"]["schemas"]
