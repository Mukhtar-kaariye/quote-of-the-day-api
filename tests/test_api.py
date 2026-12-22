"""Automated tests for the Quote-of-the-Day API."""

import pytest
from fastapi.testclient import TestClient

from src import database
from src.main import app
from src.observability import reset_rate_limiter

USER_KEY = "test-user-key"
ADMIN_KEY = "test-admin-key"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Provide a TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_quotes.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USER_API_KEY", USER_KEY)
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "60")
    reset_rate_limiter()
    with TestClient(app) as test_client:
        yield test_client


def test_web_ui_and_docs_pages(client):
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers["content-type"]
    assert "Quote of the Day" in home.text

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "text/html" in docs.headers["content-type"]
    assert "Back to app" in docs.text


def test_health_ok_without_auth(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert "x-request-id" in response.headers


def test_health_returns_503_when_db_unreachable(client, monkeypatch):
    monkeypatch.setattr(database, "check_db", lambda: False)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unreachable"}


def test_fail_closed_when_keys_missing(client, monkeypatch):
    monkeypatch.delenv("USER_API_KEY", raising=False)
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    response = client.get("/v1/quotes/daily", headers={"X-API-Key": USER_KEY})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "HTTP_503"


def test_auth_missing_and_invalid_key(client):
    missing = client.get("/v1/quotes/daily")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "HTTP_401"

    wrong = client.get("/v1/quotes/daily", headers={"X-API-Key": "wrong-key"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "HTTP_401"


def test_user_can_read_quotes(client):
    headers = {"X-API-Key": USER_KEY}

    all_resp = client.get("/v1/quotes", headers=headers)
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 15

    daily_first = client.get("/v1/quotes/daily", headers=headers)
    daily_second = client.get("/v1/quotes/daily", headers=headers)
    assert daily_first.status_code == 200
    assert daily_first.json() == daily_second.json()

    random_resp = client.get("/v1/quotes/random", headers=headers)
    assert random_resp.status_code == 200
    assert "text" in random_resp.json()
    assert "author" in random_resp.json()


def test_user_forbidden_on_admin_endpoints(client):
    headers = {"X-API-Key": USER_KEY}

    create_resp = client.post(
        "/v1/quotes",
        headers=headers,
        json={"text": "Users should not add quotes.", "author": "Tester"},
    )
    assert create_resp.status_code == 403
    assert create_resp.json()["error"]["code"] == "HTTP_403"

    delete_resp = client.delete("/v1/quotes/1", headers=headers)
    assert delete_resp.status_code == 403
    assert delete_resp.json()["error"]["code"] == "HTTP_403"


def test_admin_create_validate_and_delete_quote(client):
    headers = {"X-API-Key": ADMIN_KEY}

    invalid = client.post("/v1/quotes", headers=headers, json={"text": "hi", "author": "A"})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"

    created = client.post(
        "/v1/quotes",
        headers=headers,
        json={"text": "Testing gives confidence to change code.", "author": "QA Engineer"},
    )
    assert created.status_code == 201
    quote_id = created.json()["id"]
    assert created.json()["created_by"] == "admin"

    deleted = client.delete(f"/v1/quotes/{quote_id}", headers=headers)
    assert deleted.status_code == 204

    not_found = client.delete(f"/v1/quotes/{quote_id}", headers=headers)
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "HTTP_404"


def test_empty_database_returns_404(client):
    with database.get_connection() as conn:
        conn.execute("DELETE FROM quotes")
        conn.commit()

    headers = {"X-API-Key": USER_KEY}
    assert client.get("/v1/quotes/daily", headers=headers).status_code == 404
    assert client.get("/v1/quotes/random", headers=headers).status_code == 404


def test_rate_limit_blocks_excess_requests_but_keeps_health_open(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    reset_rate_limiter()
    headers = {"X-API-Key": USER_KEY}

    assert client.get("/v1/quotes/daily", headers=headers).status_code == 200
    assert client.get("/v1/quotes/daily", headers=headers).status_code == 200

    blocked = client.get("/v1/quotes/daily", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "retry-after" in blocked.headers

    # Health check must remain reachable even when client is rate-limited.
    assert client.get("/health").status_code == 200


def test_openapi_spec_matches_live_app(client):
    import json
    from pathlib import Path

    spec_path = Path("docs/openapi.json")
    assert spec_path.exists()
    saved_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    live_spec = client.get("/openapi.json").json()
    assert saved_spec == live_spec
    assert saved_spec["info"]["version"] == "1.0.0"
    assert "401" in saved_spec["paths"]["/v1/quotes/daily"]["get"]["responses"]
    assert "403" in saved_spec["paths"]["/v1/quotes"]["post"]["responses"]
