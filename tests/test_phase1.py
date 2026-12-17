"""Phase 1 tests: domain contracts, health roadmap, and API doc intake."""

from fastapi.testclient import TestClient

from app.main import PROJECTS, app
from app.models import IntegrationStage, ModuleType

client = TestClient(app)


def setup_function() -> None:
    PROJECTS.clear()


def test_health_reports_phase_1_and_six_modules() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()

    assert data["current_phase"] >= 1
    assert len(data["phases"]) == 5
    assert data["phases"][0]["status"] == "completed"
    assert data["required_modules"] == [m.value for m in ModuleType]


def test_calendly_intake_and_lookup() -> None:
    payload = {
        "app_name": "Calendly",
        "doc_url": "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer",
        "auth_preference": "oauth2_read_only",
    }
    create_resp = client.post("/api/projects/intake", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()

    assert created["app_name"] == "Calendly"
    assert created["stage"] == IntegrationStage.INTAKE.value
    assert created["project_id"].startswith("ce-int-")

    get_resp = client.get(f"/api/projects/{created['project_id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["doc_url"] == payload["doc_url"]


def test_intake_rejects_invalid_url_and_missing_project_returns_404() -> None:
    bad_resp = client.post(
        "/api/projects/intake",
        json={"app_name": "Calendly", "doc_url": "not-a-valid-url"},
    )
    assert bad_resp.status_code == 422

    missing_resp = client.get("/api/projects/ce-int-missing")
    assert missing_resp.status_code == 404
