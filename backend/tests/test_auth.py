from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_v1_routes_reject_requests_without_api_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_token", "test-api-key")

    with TestClient(app) as client:
        response = client.get("/v1/metrics/overview")

    assert response.status_code == 401
    assert response.json()["detail"] == "A valid GraphMind API key is required"


def test_valid_api_key_reaches_the_route(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_token", "test-api-key")

    with TestClient(app) as client:
        response = client.get(
            "/v1/metrics/overview",
            headers={"X-GraphMind-API-Key": "test-api-key"},
        )

    # The test app has no database pool; 503 proves the request passed auth.
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable"


def test_production_startup_requires_api_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "api_auth_token", None)

    try:
        with TestClient(app):
            pass
    except RuntimeError as exc:
        assert "API_AUTH_TOKEN" in str(exc)
    else:
        raise AssertionError("Production startup must fail without API_AUTH_TOKEN")
