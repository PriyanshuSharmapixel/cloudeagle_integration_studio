"""FastAPI application entry point for CloudEagle AI-Generated Integration Studio."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.doc_ingestor import SSRFBlockedError, ingest_api_documentation
from app.generator import DEFAULT_MODEL, SUPPORTED_MODELS, generate_integration_modules
from app.models import (
    ApiDocIntakeRequest,
    GeneratedModule,
    IntegrationProject,
    IntegrationStage,
    ModuleType,
    PhaseMetadata,
    SafeguardReport,
    StudioHealthResponse,
)
from app.safeguards import run_safeguard_scan
from app.sandbox_runner import run_sandbox_dry_run

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
FIGMA_DIR = BASE_DIR / "figma"

app = FastAPI(
    title="CloudEagle AI-Generated Integration Studio",
    description="5-Phase PM Assessment Prototype for AI-Generated SaaS Integrations",
    version="1.0.0-phase5",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/figma", StaticFiles(directory=str(FIGMA_DIR)), name="figma")

# In-memory project registry for studio lifecycle verification.
PROJECTS: dict[str, IntegrationProject] = {}

PHASE_ROADMAP: list[PhaseMetadata] = [
    PhaseMetadata(
        phase=1,
        name="Product Strategy, Domain Contracts & API Foundation",
        status="completed",
        deliverable_ref="docs/01_pm_strategy_and_gtm.md",
    ),
    PhaseMetadata(
        phase=2,
        name="Figma UI/UX Design Frames & Interactive Web Shell",
        status="completed",
        deliverable_ref="figma/cloudeagle_studio_frames.svg",
    ),
    PhaseMetadata(
        phase=3,
        name="Safeguards, AST Policy Gate & Sandbox-to-Prod Engine",
        status="completed",
        deliverable_ref="docs/03_safeguards_and_sandbox_architecture.md",
    ),
    PhaseMetadata(
        phase=4,
        name="AI 6-Module Synthesizer & Model Selection",
        status="completed",
        deliverable_ref="docs/04_ai_model_selection_and_prototype.md",
    ),
    PhaseMetadata(
        phase=5,
        name="End-to-End Wiring, Verification & Executive Assessment Pack",
        status="completed",
        deliverable_ref="docs/05_executive_assessment_pack.md",
    ),
]


class GenerateRequest(BaseModel):
    """Parameters controlling AI 6-module synthesis."""

    model: str = Field(default=DEFAULT_MODEL)
    prefer_live_gemini: bool = True


class SafeguardScanRequest(BaseModel):
    """Optional module override for scanning candidate code before saving."""

    modules: list[GeneratedModule] | None = None


class PromoteRequest(BaseModel):
    """Human-in-the-loop sign-off required to promote from Sandbox to Production."""

    approved_by: str = Field(..., min_length=2, max_length=120)


@app.get("/", include_in_schema=False)
def serve_studio_ui() -> FileResponse:
    """Serve the interactive CloudEagle Integration Studio web UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", response_model=StudioHealthResponse)
def get_health() -> StudioHealthResponse:
    """Return service status, active phase, and required 6-module contract."""
    return StudioHealthResponse(
        service="CloudEagle AI-Generated Integration Studio",
        current_phase=5,
        phases=PHASE_ROADMAP,
        required_modules=list(ModuleType),
    )


@app.get("/api/models")
def list_supported_models() -> dict:
    """Return CloudEagle's tiered Gemini 4 model routing strategy."""
    return {
        "default_model": DEFAULT_MODEL,
        "supported_models": list(SUPPORTED_MODELS),
        "routing": {
            "manifest_extraction": "gemini-4-hydrogen",
            "primary_codegen": "gemini-4-argon",
            "complex_repair_and_audit": "gemini-4-carbon",
            "lightweight_triage": "gemini-3.5-flash-lite",
        },
    }


@app.post("/api/projects/intake", response_model=IntegrationProject, status_code=201)
def create_integration_intake(payload: ApiDocIntakeRequest) -> IntegrationProject:
    """Register a SaaS integration request with SSRF and prompt-injection checks."""
    try:
        manifest = ingest_api_documentation(
            app_name=payload.app_name.strip(),
            doc_url=str(payload.doc_url),
            raw_spec_notes=payload.raw_spec_notes,
        )
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    project_id = f"ce-int-{uuid4().hex[:8]}"
    project = IntegrationProject(
        project_id=project_id,
        app_name=payload.app_name.strip(),
        doc_url=str(payload.doc_url),
        auth_preference=payload.auth_preference,
        raw_spec_notes=manifest.sanitized_notes or None,
        manifest=manifest,
        stage=IntegrationStage.INTAKE,
    )
    PROJECTS[project_id] = project
    return project


@app.post("/api/projects/{project_id}/generate", response_model=IntegrationProject)
def generate_project_code(
    project_id: str,
    payload: GenerateRequest | None = None,
) -> IntegrationProject:
    """Synthesize all 6 required integration modules from the project's API manifest."""
    project = PROJECTS.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    if project.manifest is None:
        project.manifest = ingest_api_documentation(
            app_name=project.app_name,
            doc_url=project.doc_url,
            raw_spec_notes=project.raw_spec_notes,
        )

    req = payload or GenerateRequest()
    modules, model_used = generate_integration_modules(
        manifest=project.manifest,
        auth_preference=project.auth_preference,
        model=req.model,  # type: ignore[arg-type]
        prefer_live_gemini=req.prefer_live_gemini,
    )
    project.modules = modules
    project.model_used = model_used
    project.stage = IntegrationStage.GENERATED
    return project


@app.post("/api/projects/{project_id}/safeguards", response_model=SafeguardReport)
def scan_project_safeguards(
    project_id: str,
    payload: SafeguardScanRequest | None = None,
) -> SafeguardReport:
    """Run the static AST security & policy gate on the project's modules."""
    project = PROJECTS.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    target_modules = payload.modules if payload and payload.modules is not None else project.modules
    allowed_hosts = project.manifest.allowed_hosts if project.manifest else []
    report = run_safeguard_scan(
        modules=target_modules,
        allowed_hosts=allowed_hosts,
        read_only=True,
    )
    if payload and payload.modules is not None:
        project.modules = payload.modules
    project.safeguard_report = report
    if report.passed:
        project.stage = IntegrationStage.SAFEGUARD_PASSED
    return report


@app.post("/api/projects/{project_id}/sandbox-run", response_model=IntegrationProject)
def execute_project_sandbox(
    project_id: str,
    payload: SafeguardScanRequest | None = None,
) -> IntegrationProject:
    """Run AST safeguards and execute an isolated Sandbox dry-run."""
    project = PROJECTS.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    target_modules = payload.modules if payload and payload.modules is not None else project.modules
    if payload and payload.modules is not None:
        project.modules = payload.modules

    allowed_hosts = project.manifest.allowed_hosts if project.manifest else []
    safeguard_report, sandbox_result = run_sandbox_dry_run(
        app_name=project.app_name,
        modules=target_modules,
        allowed_hosts=allowed_hosts,
    )
    project.safeguard_report = safeguard_report
    project.sandbox_result = sandbox_result
    if safeguard_report.passed and sandbox_result.status == "passed":
        project.stage = IntegrationStage.SANDBOX_VERIFIED
    return project


@app.post("/api/projects/{project_id}/promote", response_model=IntegrationProject)
def promote_project_to_production(
    project_id: str,
    payload: PromoteRequest,
) -> IntegrationProject:
    """Enforce Sandbox-before-Production promotion gate with owner sign-off."""
    project = PROJECTS.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    if not project.safeguard_report or not project.safeguard_report.passed:
        raise HTTPException(
            status_code=409,
            detail="Production promotion blocked: AST Safeguard Policy Gate has not passed.",
        )
    if not project.sandbox_result or project.sandbox_result.status != "passed":
        raise HTTPException(
            status_code=409,
            detail="Production promotion blocked: Isolated Sandbox dry-run must pass first.",
        )

    project.prod_approved_by = payload.approved_by.strip()
    project.stage = IntegrationStage.PROD_ACTIVE
    return project


@app.get("/api/projects/{project_id}", response_model=IntegrationProject)
def get_integration_project(project_id: str) -> IntegrationProject:
    """Retrieve a registered integration project by ID."""
    project = PROJECTS.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@app.get("/api/projects", response_model=list[IntegrationProject])
def list_integration_projects() -> list[IntegrationProject]:
    """List all integration projects created in this studio session."""
    return list(PROJECTS.values())
