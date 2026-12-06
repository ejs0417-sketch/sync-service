from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import pytest

from phone_log import create_app


@pytest.mark.parametrize(
    "path",
    ["/api/notifications", "/api/locations", "/api/calls", "/api/screen"],
)
def test_missing_and_wrong_token(client, path):
    missing = client.post(path, json={"text": "x", "lat": 37.5, "lng": 127.0})
    assert missing.status_code == 401
    assert missing.get_json()["error"] == "unauthorized"

    wrong = client.post(
        path,
        json={"text": "x"},
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert wrong.status_code == 401
    assert wrong.get_json()["ok"] is False


def test_bearer_header_and_query_token(client):
    bearer = client.post(
        "/api/notifications",
        json={"text": "bearer"},
        headers={"Authorization": "Bearer test-token"},
    )
    assert bearer.status_code == 201

    query = client.post("/api/locations?token=test-token", json={"lat": 37.1, "lng": 127.1})
    assert query.status_code == 201

    body = client.post("/api/calls", json={"token": "test-token", "direction": "missed", "number": "010"})
    assert body.status_code == 201


def test_dashboard_password_is_not_an_ingest_token(client):
    response = client.post(
        "/api/notifications",
        json={"text": "no"},
        headers={"X-Ingest-Token": "test-pass"},
    )
    assert response.status_code == 401


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["ok"] is True


def test_summary_requires_login(client):
    response = client.get("/api/summary")
    assert response.status_code == 401
    assert response.get_json()["error"] == "unauthorized"


def _session_cookie(response):
    cookies = response.headers.getlist("Set-Cookie")
    match = [item for item in cookies if item.startswith("session=")]
    assert match, cookies
    return match[-1]


def test_login_cookie_is_persistent(client, app):
    bad = client.post("/login", data={"password": "nope"})
    assert bad.status_code == 401
    assert "session=" not in bad.headers.get("Set-Cookie", "")

    good = client.post("/login", data={"password": "test-pass"})
    cookie = _session_cookie(good)
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    assert "Secure" not in cookie
    expires_at = parsedate_to_datetime(cookie.split("Expires=")[1].split(";")[0])
    remaining = expires_at - datetime.now(timezone.utc)
    assert 364 <= remaining.days <= 366

    value = cookie.split(";", 1)[0].split("=", 1)[1]
    fresh = app.test_client()
    fresh.set_cookie("session", value)
    assert fresh.get("/").status_code == 200
    assert fresh.get("/api/summary").status_code == 200

    logged_out = fresh.post("/logout")
    cleared = _session_cookie(logged_out)
    assert "Max-Age=0" in cleared
    assert fresh.get("/api/summary").status_code == 401


def test_production_login_cookie_is_secure(tmp_path):
    database = tmp_path / "secure.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{database}",
            "INGEST_TOKEN": "test-token",
            "DASHBOARD_PASSWORD": "test-pass",
            "SECRET_KEY": "test-secret",
            "SECURE_COOKIES": True,
            "NOMINATIM_ENABLED": False,
        }
    )
    client = app.test_client()
    response = client.post("/login", data={"password": "test-pass"})
    cookie = _session_cookie(response)
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_login_logout_and_dashboard(client):
    page = client.get("/")
    assert page.status_code == 302
    assert "/login" in page.headers["Location"]

    login_page = client.get("/login")
    assert "비밀번호" in login_page.get_data(as_text=True)

    bad = client.post("/login", data={"password": "nope"})
    assert bad.status_code == 401
    assert "맞지 않습니다" in bad.get_data(as_text=True)
    assert client.get("/api/summary").status_code == 401

    good = client.post("/login", data={"password": "test-pass"})
    assert good.status_code == 302
    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    assert "포켓로그" in html
    assert 'id="map"' in html
    assert "통화 기록" in html

    summary = client.get("/api/summary")
    assert summary.status_code == 200
    assert summary.get_json()["ok"] is True

    client.post("/logout")
    assert client.get("/api/summary").status_code == 401


def test_unconfigured_secrets(tmp_path):
    database = tmp_path / "empty.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{database}",
            "INGEST_TOKEN": "",
            "DASHBOARD_PASSWORD": "",
            "SECRET_KEY": "secret",
            "NOMINATIM_ENABLED": False,
        }
    )
    client = app.test_client()
    ingest = client.post("/api/notifications", json={"text": "x"})
    assert ingest.status_code == 503
    assert ingest.get_json()["error"] == "not_configured"
    login = client.post("/login", data={"password": "anything"})
    assert login.status_code == 503
    assert "DASHBOARD_PASSWORD" in login.get_data(as_text=True)


def test_login_lockout(client):
    for _ in range(8):
        response = client.post("/login", data={"password": "wrong"})
        assert response.status_code == 401
    locked = client.post("/login", data={"password": "test-pass"})
    assert locked.status_code == 429
