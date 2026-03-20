def test_create_and_fetch_trader(client):
    create_response = client.post(
        "/api/traders",
        json={
            "wallet_address": "0x123",
            "display_name": "Desk One",
            "notes": "tracked for macro markets",
            "tracking_enabled": True,
        },
    )

    assert create_response.status_code == 201
    trader = create_response.json()
    assert trader["wallet_address"] == "0x123"
    assert trader["display_name"] == "Desk One"

    get_response = client.get(f"/api/traders/{trader['id']}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == trader["id"]


def test_rankings_lists_created_trader(client):
    client.post(
        "/api/traders",
        json={
            "wallet_address": "0xabc",
            "display_name": "Ranked Trader",
            "tracking_enabled": True,
        },
    )

    response = client.get("/api/traders/rankings")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["display_name"] == "Ranked Trader"
