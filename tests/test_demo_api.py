from app.demo.demo_scenarios import DemoScenarioService


def test_demo_overview_endpoint(client, execution_dataset):
    response = client.get("/api/demo/overview")

    assert response.status_code == 200
    payload = response.json()
    assert payload["title"]
    assert payload["counts"]["signals"] >= 1
    assert len(payload["scenarios"]) >= 6


def test_demo_scenarios_endpoint_is_deterministic(client, db_session, execution_dataset):
    first = client.get("/api/demo/scenarios/signal_to_simulation")
    second = client.get("/api/demo/scenarios/signal_to_simulation")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    service = DemoScenarioService(db_session)
    scenario = service.get_scenario("execution_boundary_and_stub_lifecycle")
    assert scenario is not None
    assert scenario.name == "execution_boundary_and_stub_lifecycle"


def test_demo_scenarios_list_endpoint(client, execution_dataset):
    response = client.get("/api/demo/scenarios")

    assert response.status_code == 200
    names = {item["name"] for item in response.json()}
    assert "operational_safety_review" in names
    assert "readiness_and_guardrails" in names
