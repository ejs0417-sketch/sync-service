def login(client):
    assert client.post("/login", data={"password": "test-pass"}).status_code == 302


def test_ping_requires_token(client, token_header):
    missing = client.get("/api/ping")
    assert missing.status_code == 401
    ok = client.get("/api/ping", headers=token_header)
    assert ok.status_code == 200
    assert ok.get_json()["service"] == "phone-log"
    posted = client.post("/api/ping", headers={"Authorization": "Bearer test-token"})
    assert posted.status_code == 200


def test_batch_notifications_and_duplicate_client_id(client, token_header):
    body = {
        "items": [
            {
                "client_id": "n1",
                "app": "카카오톡",
                "text": "하나",
                "timestamp": "2026-12-06 10:00:00",
            },
            {
                "client_id": "n2",
                "app": "문자",
                "text": "둘",
                "timestamp": "2026-12-06 10:01:00",
            },
        ]
    }
    first = client.post("/api/notifications", headers=token_header, json=body)
    assert first.status_code == 201
    payload = first.get_json()
    assert payload["inserted"] == 2
    assert payload["skipped"] == 0
    assert len(payload["ids"]) == 2

    again = client.post("/api/notifications", headers=token_header, json=body)
    assert again.status_code == 201
    assert again.get_json()["inserted"] == 0
    assert again.get_json()["skipped"] == 2
    assert again.get_json()["ids"] == payload["ids"]

    login(client)
    notes = client.get("/api/summary?date=2026-12-06").get_json()["notifications"]
    assert len(notes) == 2
    assert {row["body"] for row in notes} == {"하나", "둘"}


def test_location_array_and_call_log_id(client, token_header):
    locations = client.post(
        "/api/locations",
        headers=token_header,
        json=[
            {
                "client_id": "l1",
                "lat": 37.5,
                "lng": 127.0,
                "battery": 50,
                "timestamp": "2026-12-06 12:00:00",
            },
            {
                "client_id": "l2",
                "lat": 37.6,
                "lng": 127.1,
                "battery": "49%",
                "timestamp": "2026-12-06 12:05:00",
            },
        ],
    )
    assert locations.status_code == 201
    assert locations.get_json()["inserted"] == 2

    first_call = client.post(
        "/api/calls",
        headers=token_header,
        json={
            "call_log_id": "42",
            "direction": "missed",
            "number": "010-3333-4444",
            "name": "택배",
            "duration": 0,
            "timestamp": "2026-12-06 12:10:00",
        },
    )
    second_call = client.post(
        "/api/calls",
        headers=token_header,
        json={
            "callLogId": "42",
            "type": "blocked",
            "phone": "010-3333-4444",
            "timestamp": "2026-12-06 12:10:00",
        },
    )
    assert first_call.status_code == 201
    assert second_call.status_code == 201
    assert first_call.get_json()["id"] == second_call.get_json()["id"]
    assert "ids" not in first_call.get_json()

    login(client)
    day = client.get("/api/summary?date=2026-12-06").get_json()
    assert len(day["track"]) == 2
    assert day["battery"] == 49
    assert len(day["calls"]) == 1
    assert day["calls"][0]["direction"] == "missed"
    assert day["calls"][0]["contact_name"] == "택배"
