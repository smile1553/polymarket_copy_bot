def test_pause_and_resume_flow(client):
    pause_response = client.post("/api/control/pause")
    assert pause_response.status_code == 200
    assert pause_response.json()["status"] == "paused"

    resume_response = client.post("/api/control/resume")
    assert resume_response.status_code == 200
    assert resume_response.json()["status"] == "running"


def test_emergency_stop_sets_system_status(client):
    response = client.post("/api/control/emergency-stop")
    assert response.status_code == 200
    assert response.json()["status"] == "emergency_stopped"

    status_response = client.get("/api/system/status")
    assert status_response.status_code == 200
    assert status_response.json()["control_status"] == "emergency_stopped"
