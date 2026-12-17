"""Phase 4 tests: AI 6-module generation, model selection, and AST+Sandbox compatibility."""

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import PROJECTS, app
from app.models import IntegrationStage, ModuleType

client = TestClient(app)


def setup_function() -> None:
    PROJECTS.clear()


def test_health_and_models_catalog_phase_4() -> None:
    health = client.get("/api/health").json()
    assert health["current_phase"] >= 4
    assert health["phases"][3]["status"] == "completed"

    models_resp = client.get("/api/models")
    assert models_resp.status_code == 200
    models_data = models_resp.json()
    assert models_data["default_model"] == "gemini-4-argon"
    assert "gemini-4-carbon" in models_data["supported_models"]
    assert "gemini-4-hydrogen" in models_data["supported_models"]


def test_generate_six_modules_passes_ast_and_sandbox_and_promotes() -> None:
    create_resp = client.post(
        "/api/projects/intake",
        json={
            "app_name": "Calendly",
            "doc_url": "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer",
            "auth_preference": "oauth2_read_only",
        },
    )
    assert create_resp.status_code == 201
    pid = create_resp.json()["project_id"]

    gen_resp = client.post(
        f"/api/projects/{pid}/generate",
        json={"model": "gemini-4-argon", "prefer_live_gemini": False},
    )
    assert gen_resp.status_code == 200
    generated = gen_resp.json()
    assert generated["stage"] == IntegrationStage.GENERATED.value
    assert "gemini-4-argon" in generated["model_used"]

    module_types = [m["module_type"] for m in generated["modules"]]
    assert module_types == [m.value for m in ModuleType]
    for mod in generated["modules"]:
        assert mod["line_count"] > 5

    # Generated modules must cleanly pass AST + Sandbox dry-run.
    sbx_resp = client.post(f"/api/projects/{pid}/sandbox-run")
    assert sbx_resp.status_code == 200
    verified = sbx_resp.json()
    assert verified["safeguard_report"]["passed"] is True
    assert verified["sandbox_result"]["status"] == "passed"
    assert verified["stage"] == IntegrationStage.SANDBOX_VERIFIED.value

    # Promote to Production after Sandbox pass.
    promo_resp = client.post(
        f"/api/projects/{pid}/promote",
        json={"approved_by": "pm-lead@cloudeagle.ai"},
    )
    assert promo_resp.status_code == 200
    assert promo_resp.json()["stage"] == IntegrationStage.PROD_ACTIVE.value


def test_live_gemini_interactions_path_with_mocked_sdk(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-for-mocked-sdk")

    mocked_payload = {
        "modules": [
            {
                "module_type": m.value,
                "filename": f"{m.value}.py",
                "title": m.value.replace("_", " ").title(),
                "summary": f"Generated {m.value}",
                "code": f"def run_{m.value}():\n    return 'ok'\n",
            }
            for m in ModuleType
        ]
    }
    captured_calls: list[dict] = []

    class FakeInteractions:
        def create(self, **kwargs):
            captured_calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps(mocked_payload))

    class FakeClient:
        def __init__(self, api_key: str):
            self.api_key = api_key
            self.interactions = FakeInteractions()

    import google.genai as genai_mod

    monkeypatch.setattr(genai_mod, "Client", FakeClient)

    create_resp = client.post(
        "/api/projects/intake",
        json={
            "app_name": "Calendly",
            "doc_url": "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer",
        },
    )
    pid = create_resp.json()["project_id"]

    gen_resp = client.post(
        f"/api/projects/{pid}/generate",
        json={"model": "gemini-4-carbon", "prefer_live_gemini": True},
    )
    assert gen_resp.status_code == 200
    data = gen_resp.json()
    assert data["model_used"] == "gemini-4-carbon (live_gemini_interactions)"
    assert len(captured_calls) == 1
    assert captured_calls[0]["model"] == "gemini-4-carbon"
    assert captured_calls[0]["response_format"]["mime_type"] == "application/json"
