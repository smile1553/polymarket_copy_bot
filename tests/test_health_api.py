def test_health_endpoint(client):
    response = client.get("/api/system/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["control_status"] == "running"


def test_system_status_endpoint(client):
    response = client.get("/api/system/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["control_status"] == "running"
    assert payload["tracked_traders"] == 0
