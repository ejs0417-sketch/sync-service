from datetime import datetime, timedelta

from phone_log.stay import find_current_stay, haversine_m


class Point:
    def __init__(self, lat, lng, recorded_at, address=""):
        self.latitude = lat
        self.longitude = lng
        self.recorded_at = recorded_at
        self.address = address


def test_same_place_within_radius():
    assert haversine_m(37.55, 126.99, 37.5504, 126.99) < 80
    assert haversine_m(37.55, 126.99, 37.552, 126.99) > 100


def test_current_stay_uses_trailing_points_until_now_when_fresh():
    start = datetime(2026, 12, 7, 3, 0)
    rows = [
        Point(37.50, 126.97, start, "출발"),
        Point(37.5510, 126.9880, start + timedelta(minutes=40), "남산"),
        Point(37.5512, 126.9881, start + timedelta(minutes=55), "남산"),
        Point(37.5511, 126.9882, start + timedelta(minutes=70), "남산"),
    ]
    now = rows[-1].recorded_at + timedelta(minutes=4)
    stay = find_current_stay(rows, now)
    assert stay["points"] == 3
    assert stay["ongoing"] is True
    assert stay["since"] == rows[1].recorded_at
    assert stay["duration_seconds"] == 34 * 60
    assert stay["address"] == "남산"


def test_stale_stay_ends_at_the_last_point():
    start = datetime(2026, 12, 7, 3, 0)
    rows = [
        Point(37.5510, 126.9880, start),
        Point(37.5511, 126.9881, start + timedelta(minutes=25)),
    ]
    now = rows[-1].recorded_at + timedelta(hours=3)
    stay = find_current_stay(rows, now)
    assert stay["ongoing"] is False
    assert stay["duration_seconds"] == 25 * 60
    assert stay["until"] == rows[-1].recorded_at


def test_a_long_gap_ends_the_continuous_stay():
    start = datetime(2026, 12, 7, 3, 0)
    rows = [
        Point(37.5510, 126.9880, start),
        Point(37.5511, 126.9881, start + timedelta(hours=3)),
        Point(37.5512, 126.9882, start + timedelta(hours=3, minutes=10)),
    ]
    now = rows[-1].recorded_at + timedelta(minutes=2)
    stay = find_current_stay(rows, now)
    assert stay["points"] == 2
    assert stay["since"] == rows[1].recorded_at
    assert stay["ongoing"] is True


def test_one_point_is_not_a_stay():
    now = datetime(2026, 12, 7, 4, 0)
    assert find_current_stay([Point(37.5, 127.0, now)], now) is None


def test_jitter_outside_radius_breaks_the_stay(client, token_header):
    client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": 37.60, "lng": 127.00, "timestamp": "2026-12-01 10:00:00", "client_id": "stay-far"},
    )
    client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": 37.5000, "lng": 127.0000, "timestamp": "2026-12-01 11:00:00", "client_id": "stay-a"},
    )
    client.post(
        "/api/locations",
        headers=token_header,
        json={"lat": 37.5003, "lng": 127.0001, "timestamp": "2026-12-01 11:20:00", "client_id": "stay-b"},
    )
    assert client.post("/login", data={"password": "test-pass"}).status_code == 302
    stay = client.get("/api/summary?date=2026-12-01").get_json()["current_stay"]
    assert stay["points"] == 2
    assert stay["ongoing"] is False
    assert stay["duration_seconds"] == 20 * 60
    assert stay["since"].startswith("2026-12-01T02:00:00")
