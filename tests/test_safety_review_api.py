def test_threat_model_and_checklist_api(client, execution_dataset):
    threat_run = client.post("/api/execution/threat-model/run")
    assert threat_run.status_code == 201
    assert len(threat_run.json()) >= 3

    threat_list = client.get("/api/execution/threat-model?category=execution")
    assert threat_list.status_code == 200
    assert len(threat_list.json()) >= 1

    checklist_run = client.post(
        "/api/execution/checklists/run",
        json={"checklist_type": "pre_deploy", "environment_name": "local"},
    )
    assert checklist_run.status_code == 201
    checklist_id = checklist_run.json()["id"]

    checklist_get = client.get(f"/api/execution/checklists/{checklist_id}")
    assert checklist_get.status_code == 200


def test_runbook_crud_api(client):
    create_response = client.post(
        "/api/execution/runbooks",
        json={
            "name": "API Emergency Stop",
            "runbook_type": "emergency_stop",
            "version": "1.0",
            "content_markdown": "# Stop\n\nUse emergency stop.",
            "is_active": True,
        },
    )
    assert create_response.status_code == 201
    runbook_id = create_response.json()["id"]

    list_response = client.get("/api/execution/runbooks?runbook_type=emergency_stop")
    assert list_response.status_code == 200
    assert len(list_response.json()) >= 1

    update_response = client.patch(
        f"/api/execution/runbooks/{runbook_id}",
        json={"version": "1.1", "is_active": False},
    )
    assert update_response.status_code == 200
    assert update_response.json()["version"] == "1.1"


def test_security_review_api(client, execution_dataset):
    client.post(
        "/api/execution/runbooks",
        json={
            "name": "Incident Response",
            "runbook_type": "incident_response",
            "version": "1.0",
            "content_markdown": "# Incident\n\nRespond.",
            "is_active": True,
        },
    )
    client.post(
        "/api/execution/runbooks",
        json={
            "name": "Connector Review",
            "runbook_type": "connector_review",
            "version": "1.0",
            "content_markdown": "# Connector\n\nReview.",
            "is_active": True,
        },
    )

    review_run = client.post("/api/execution/security-reviews/run", json={"environment_name": "local"})
    assert review_run.status_code == 201
    report_id = review_run.json()["id"]

    review_get = client.get(f"/api/execution/security-reviews/{report_id}")
    assert review_get.status_code == 200

    review_list = client.get("/api/execution/security-reviews?environment_name=local")
    assert review_list.status_code == 200
    assert len(review_list.json()) >= 1
