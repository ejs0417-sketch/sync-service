import json

from phone_log.db import session_scope
from phone_log.geocode import lookup_address
from phone_log.models import Notification


def login(client):
    assert client.post("/login", data={"password": "test-pass"}).status_code == 302


def test_notification_json_aliases_and_long_text(client, token_header):
    response = client.post(
        "/api/notifications",
        headers=token_header,
        json={
            "appName": "네이버",
            "notification_title": "알림",
            "text": "짧음",
            "big_text": "더 긴 본문입니다",
            "packageName": "com.nhn.android.search",
        },
    )
    assert response.status_code == 201
    login(client)
    row = client.get("/api/summary").get_json()["notifications"][0]
    assert row["app_name"] == "네이버"
    assert row["title"] == "알림"
    assert row["body"] == "더 긴 본문입니다"
    assert row["package"] == "com.nhn.android.search"


def test_form_encoded_notification_and_plain_body(client, token_header):
    form = client.post(
        "/api/notifications",
        headers=token_header,
        data={"app": "문자", "title": "인증", "text": "1234", "timestamp": "1704067200"},
        content_type="application/x-www-form-urlencoded",
    )
    assert form.status_code == 201

    plain = client.post(
        "/api/notifications?app=카카오톡&title=홍길동&timestamp=2026-12-06%2012:00:00",
        data="지금 어디야?".encode(),
        headers={**token_header, "Content-Type": "text/plain; charset=utf-8"},
    )
    assert plain.status_code == 201
    login(client)
    january = client.get("/api/summary?date=2024-01-01").get_json()["notifications"]
    assert january[0]["app_name"] == "문자"
    assert january[0]["body"] == "1234"
    december = client.get("/api/summary?date=2026-12-06").get_json()["notifications"]
    assert december[0]["app_name"] == "카카오톡"
    assert december[0]["body"] == "지금 어디야?"


def test_missing_fields_and_invalid_json(client, token_header):
    empty = client.post("/api/notifications", headers=token_header, json={})
    assert empty.status_code == 201

    broken = client.post(
        "/api/notifications",
        data=b'{"text": "unterminated}',
        headers={**token_header, "Content-Type": "application/json"},
    )
    assert broken.status_code == 400
    assert broken.get_json()["error"] == "invalid_json"

    slash = client.post("/api/notifications/", headers=token_header, json={"text": "ok"})
    assert slash.status_code == 201


def test_token_in_body_is_not_stored(client, app, token_header):
    response = client.post(
        "/api/notifications",
        json={"token": "test-token", "text": "hello", "title": "제목"},
    )
    assert response.status_code == 201
    with app.app_context():
        with session_scope() as db:
            row = db.query(Notification).one()
            blob = json.dumps(
                {"app": row.app_name, "title": row.title, "body": row.body, "package": row.package},
                ensure_ascii=False,
            )
    assert "test-token" not in blob
    assert "hello" in blob


def test_location_form_aliases_battery_and_seoul_day(client, token_header):
    response = client.post(
        "/api/locations?token=test-token",
        data={
            "latitude": "37.5665",
            "longitude": "126.9780",
            "battery_percent": "85%",
            "acc": "12.5 m",
            "timestamp": "2026-12-06 23:30:00",
        },
    )
    assert response.status_code == 201
    login(client)
    same_day = client.get("/api/summary?date=2026-12-06").get_json()
    next_day = client.get("/api/summary?date=2026-12-07").get_json()
    assert len(same_day["track"]) == 1
    point = same_day["track"][0]
    assert point["lat"] == 37.5665
    assert point["lng"] == 126.978
    assert point["accuracy"] == 12.5
    assert same_day["battery"] == 85
    assert next_day["track"] == []
    assert next_day["latest_location"]["lat"] == 37.5665


def test_track_is_ordered_earliest_first(client, token_header):
    client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": 37.55, "lng": 126.98, "timestamp": "2026-12-08 18:00:00", "client_id": "order-late"},
    )
    client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": 37.50, "lng": 126.97, "timestamp": "2026-12-08 09:00:00", "client_id": "order-early"},
    )
    login(client)
    track = client.get("/api/summary?date=2026-12-08").get_json()["track"]
    assert [point["lat"] for point in track] == [37.5, 37.55]


def test_unreplaced_magic_text_is_stored_without_coords(client, token_header):
    response = client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": "{last_loc_lat}", "lng": "{last_loc_long}", "battery": "{battery}", "timestamp": "{system_time}"},
    )
    assert response.status_code == 201
    login(client)
    summary = client.get("/api/summary").get_json()
    assert summary["latest_location"] is None
    assert summary["battery"] is None
    assert summary["last_seen"] is not None


def test_notification_search_and_app_filter(client, token_header):
    client.post(
        "/api/notifications",
        headers=token_header,
        json={"app": "카카오톡", "title": "김민수", "text": "광화문에서 보자", "timestamp": "2026-12-06 12:00:00"},
    )
    client.post(
        "/api/notifications",
        headers=token_header,
        json={"app": "삼성 헬스", "title": "걸음", "text": "6240걸음", "timestamp": "2026-12-06 12:05:00"},
    )
    login(client)
    searched = client.get("/api/summary?date=2026-12-06&q=광화문").get_json()["notifications"]
    assert len(searched) == 1
    assert searched[0]["app_name"] == "카카오톡"
    by_app = client.get("/api/summary?date=2026-12-06&app=삼성 헬스").get_json()["notifications"]
    assert len(by_app) == 1
    assert "6240" in by_app[0]["body"]
    ordered = client.get("/api/summary?date=2026-12-06").get_json()["notifications"]
    assert [row["app_name"] for row in ordered] == ["삼성 헬스", "카카오톡"]


def test_bad_token_does_not_store(client, app):
    response = client.post("/api/notifications", json={"text": "secret text"})
    assert response.status_code == 401
    with app.app_context():
        with session_scope() as db:
            assert db.query(Notification).count() == 0


def test_geocode_uses_cache(app, monkeypatch):
    app.config["SETTINGS"]["NOMINATIM_ENABLED"] = True
    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return '{"display_name": "서울특별시 중구 세종대로"}'.encode()

    def fake_urlopen(req, timeout=0):
        calls.append(req.full_url)
        return FakeResponse()

    monkeypatch.setattr("phone_log.geocode.urlopen", fake_urlopen)
    monkeypatch.setattr("phone_log.geocode._last_request", 0.0)
    with app.app_context():
        with session_scope() as db:
            first = lookup_address(db, 37.5665, 126.9780, app.config["SETTINGS"])
            second = lookup_address(db, 37.56651, 126.97801, app.config["SETTINGS"])
    assert first == "서울특별시 중구 세종대로"
    assert second == first
    assert len(calls) == 1
