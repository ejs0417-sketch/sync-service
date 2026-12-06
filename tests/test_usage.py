from datetime import datetime

from phone_log.usage import build_usage


class Event:
    def __init__(self, kind, at, interactive=None):
        self.kind = kind
        self.occurred_at = at
        self.interactive = interactive


def test_overnight_idle_is_estimated_sleep_not_counted_as_use():
    day_start = datetime(2026, 12, 6, 15, 0)
    day_end = datetime(2026, 12, 7, 15, 0)
    usage = build_usage(
        [
            Event("screen_off", datetime(2026, 12, 6, 14, 0)),
            Event("screen_on", datetime(2026, 12, 6, 22, 0)),
            Event("screen_off", datetime(2026, 12, 7, 4, 0)),
            Event("user_present", datetime(2026, 12, 7, 8, 0)),
        ],
        day_start,
        day_end,
    )
    assert usage["sleep"]["duration_seconds"] == 8 * 3600
    assert usage["sleep"]["asleep_seconds"] == 8 * 3600
    assert usage["sleep"]["interruptions"] == []


def test_brief_phone_use_stays_inside_one_night():
    day_start = datetime(2026, 12, 6, 15, 0)
    day_end = datetime(2026, 12, 7, 15, 0)
    usage = build_usage(
        [
            Event("screen_off", datetime(2026, 12, 6, 14, 0)),
            Event("screen_on", datetime(2026, 12, 6, 18, 0)),
            Event("screen_off", datetime(2026, 12, 6, 18, 12)),
            Event("screen_on", datetime(2026, 12, 6, 22, 0)),
        ],
        day_start,
        day_end,
    )
    assert usage["sleep"]["duration_seconds"] == 8 * 3600
    assert usage["sleep"]["asleep_seconds"] == 8 * 3600 - 12 * 60
    assert len(usage["sleep"]["interruptions"]) == 1
    assert usage["sleep"]["start"] == datetime(2026, 12, 6, 14, 0)
    assert usage["idle_seconds"] > usage["used_seconds"]


def test_screen_ingest_and_summary(client, token_header):
    events = [
        {"event": "screen_off", "timestamp": "2026-12-02 23:10:00"},
        {"event": "screen_on", "timestamp": "2026-12-03 07:00:00"},
        {"event": "ping", "interactive": "off", "timestamp": "2026-12-03 15:00:00"},
        {"kind": "user_present", "time": "2026-12-03 15:05:00"},
    ]
    response = client.post("/api/screen", headers=token_header, json={"items": events})
    assert response.status_code == 201
    assert response.get_json()["inserted"] == 4
    again = client.post(
        "/api/screen",
        headers=token_header,
        json={"event": "screen_off", "timestamp": "2026-12-02 23:10:00", "client_id": "screen-dup"},
    )
    assert again.status_code == 201
    duplicate = client.post(
        "/api/screen",
        headers=token_header,
        json={"event": "screen_on", "timestamp": "2026-12-03 16:00:00", "client_id": "screen-dup"},
    )
    assert duplicate.get_json()["id"] == again.get_json()["id"]

    assert client.post("/login", data={"password": "test-pass"}).status_code == 302
    usage = client.get("/api/summary?date=2026-12-03").get_json()["usage"]
    assert usage["sleep"] is not None
    assert usage["sleep"]["duration_seconds"] >= 7 * 3600
    assert usage["idle_seconds"] > 0
    html = client.get("/").get_data(as_text=True)
    assert "사용 시간" in html
    assert "총 수면 시간" in html
    assert "취침" in html
