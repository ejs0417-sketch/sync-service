def login(client):
    assert client.post("/login", data={"password": "test-pass"}).status_code == 302


def test_call_aliases_duration_and_korean_direction(client, token_header):
    response = client.post(
        "/api/calls",
        headers=token_header,
        json={
            "call_type": "거절",
            "phone_number": "010-1111-2222",
            "contact": "이영희",
            "seconds": "1:02",
            "time": "2026-12-06 18:00:00",
        },
    )
    assert response.status_code == 201
    login(client)
    rows = client.get("/api/summary?date=2026-12-06").get_json()["calls"]
    assert len(rows) == 1
    assert rows[0]["direction"] == "rejected"
    assert rows[0]["number"] == "010-1111-2222"
    assert rows[0]["contact_name"] == "이영희"
    assert rows[0]["duration_seconds"] == 62


def test_call_missing_fields(client, token_header):
    response = client.post("/api/calls", headers=token_header, json={})
    assert response.status_code == 201
    login(client)
    rows = client.get("/api/summary").get_json()["calls"]
    assert len(rows) == 1
    assert rows[0]["direction"] == ""
    assert rows[0]["number"] == ""
    assert rows[0]["duration_seconds"] is None


def test_call_form_missing_fields_and_filters(client, token_header):
    samples = [
        {"direction": "incoming", "call_number": "010-2345-6789", "call_name": "김민수", "duration": ""},
        {"direction": "outgoing", "number": "01099998888", "name": "엄마", "duration": "12.8"},
        {"direction": "missed", "phone": "010-3333-4444", "contact_name": "택배"},
        {"type": "answered", "number": "010-2345-6789", "name": "김민수"},
        {"event": "ended", "number": "01023456789", "name": "김민수", "call_duration": "00:03:06"},
    ]
    for sample in samples:
        sample["timestamp"] = "2026-12-06 19:10:00"
        response = client.post(
            "/api/calls",
            headers=token_header,
            data=sample,
            content_type="application/x-www-form-urlencoded",
        )
        assert response.status_code == 201

    login(client)
    day = client.get("/api/summary?date=2026-12-06").get_json()["calls"]
    assert len(day) == 5

    missed = client.get("/api/summary?date=2026-12-06&call_type=missed").get_json()["calls"]
    assert len(missed) == 1
    assert missed[0]["contact_name"] == "택배"

    by_name = client.get("/api/summary?date=2026-12-06&call_q=김민").get_json()["calls"]
    assert {row["direction"] for row in by_name} == {"incoming", "answered", "ended"}

    by_digits = client.get("/api/summary?date=2026-12-06&call_q=9999").get_json()["calls"]
    assert len(by_digits) == 1
    assert by_digits[0]["direction"] == "outgoing"
    assert by_digits[0]["duration_seconds"] == 13

    ended = client.get("/api/summary?date=2026-12-06&call_type=ended").get_json()["calls"]
    assert ended[0]["duration_seconds"] == 186

    other_day = client.get("/api/summary?date=2026-12-05&call_q=김민수").get_json()["calls"]
    assert other_day == []
