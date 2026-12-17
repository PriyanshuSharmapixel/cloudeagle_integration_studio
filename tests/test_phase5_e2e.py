"""Phase 5 end-to-end tests: complete 5-phase readiness, UI wiring, and full Calendly flow."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import PROJECTS, app
from app.models import IntegrationStage, ModuleType

client = TestClient(app)


def setup_function() -> None:
    PROJECTS.clear()


def test_all_five_phases_completed_and_docs_present() -> None:
    health = client.get("/api/health").json()
    assert health["current_phase"] == 5
    assert all(p["status"] == "completed" for p in health["phases"])

    root = Path(__file__).resolve().parent.parent
    expected_docs = [
        root / "docs" / "01_pm_strategy_and_gtm.md",
        root / "docs" / "02_figma_ui_ux_spec.md",
        root / "docs" / "03_safeguards_and_sandbox_architecture.md",
        root / "docs" / "04_ai_model_selection_and_prototype.md",
        root / "docs" / "05_executive_assessment_pack.md",
        root / "figma" / "cloudeagle_studio_frames.svg",
    ]
    for path in expected_docs:
        assert path.exists() and path.stat().st_size > 200


def test_frontend_wired_to_all_lifecycle_endpoints() -> None:
    js_text = client.get("/static/app.js").text
    for endpoint_frag in ("/api/projects/intake", "/generate", "/sandbox-run", "/promote"):
        assert endpoint_frag in js_text


def test_full_end_to_end_calendly_lifecycle() -> None:
    # 1. Intake
    intake = client.post(
        "/api/projects/intake",
        json={
            "app_name": "Calendly",
            "doc_url": "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer",
            "auth_preference": "oauth2_read_only",
        },
    )
    assert intake.status_code == 201
    pid = intake.json()["project_id"]

    # 2. AI 6-Module Generation
    gen = client.post(
        f"/api/projects/{pid}/generate",
        json={"model": "gemini-4-argon", "prefer_live_gemini": False},
    )
    assert gen.status_code == 200
    assert len(gen.json()["modules"]) == len(ModuleType)

    # 3. Safeguards + Sandbox Dry-Run
    sbx = client.post(f"/api/projects/{pid}/sandbox-run")
    assert sbx.status_code == 200
    sbx_data = sbx.json()
    assert sbx_data["stage"] == IntegrationStage.SANDBOX_VERIFIED.value
    assert sbx_data["safeguard_report"]["passed"] is True
    assert sbx_data["sandbox_result"]["records_fetched"] == 4
    assert sbx_data["sandbox_result"]["rate_limit_retries"] == 1

    # 4. Production Promotion
    promo = client.post(
        f"/api/projects/{pid}/promote",
        json={"approved_by": "ciso-review@cloudeagle.ai"},
    )
    assert promo.status_code == 200
    assert promo.json()["stage"] == IntegrationStage.PROD_ACTIVE.value
