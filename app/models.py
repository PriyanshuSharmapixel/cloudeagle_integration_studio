"""Domain contracts for the CloudEagle AI-Generated Integration Studio."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class ModuleType(str, Enum):
    """The six required integration modules specified in the assessment."""

    API_CLIENT = "api_client"
    AUTH_SETUP = "auth_setup"
    USERS_USAGE = "users_usage"
    ERROR_HANDLING = "error_handling"
    PAGINATION = "pagination"
    LOGGING = "logging"


class EnvironmentTarget(str, Enum):
    """Execution environment enforcing Sandbox-before-Production promotion."""

    SANDBOX = "sandbox"
    PRODUCTION = "production"


class IntegrationStage(str, Enum):
    """Lifecycle stages for an AI-generated SaaS integration."""

    INTAKE = "intake"
    GENERATED = "generated"
    SAFEGUARD_PASSED = "safeguard_passed"
    SANDBOX_VERIFIED = "sandbox_verified"
    PROD_APPROVED = "prod_approved"
    PROD_ACTIVE = "prod_active"


class ApiDocIntakeRequest(BaseModel):
    """Customer input pointing to vendor API documentation."""

    app_name: str = Field(..., min_length=2, max_length=80, examples=["Calendly"])
    doc_url: HttpUrl = Field(
        ...,
        examples=["https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer"],
    )
    auth_preference: str = Field(
        default="oauth2_read_only",
        description="Requested least-privilege auth mode (oauth2_read_only, api_key, bearer).",
    )
    raw_spec_notes: str | None = Field(
        default=None,
        max_length=20000,
        description="Optional pasted OpenAPI/markdown snippet for offline or gated docs.",
    )


class GeneratedModule(BaseModel):
    """Single synthesized integration module."""

    module_type: ModuleType
    filename: str
    title: str
    summary: str
    code: str
    line_count: int = Field(ge=0)


class SafeguardCheck(BaseModel):
    """Individual security/governance gate result."""

    rule_id: str
    category: str
    severity: str = Field(pattern="^(info|warning|critical)$")
    passed: bool
    message: str


class SafeguardReport(BaseModel):
    """Aggregated pre-execution security and policy validation result."""

    passed: bool
    risk_score: int = Field(ge=0, le=100)
    checks: list[SafeguardCheck] = Field(default_factory=list)
    blocked_reason: str | None = None


class NormalizedUserUsage(BaseModel):
    """Canonical CloudEagle SaaS user and seat-utilization record."""

    external_user_id: str
    email: str
    name: str
    role: str
    status: str
    last_active_at: str | None = None
    monthly_events_count: int = 0
    license_tier: str = "standard"


class SandboxRunResult(BaseModel):
    """Outcome of running the generated integration in the isolated sandbox."""

    status: str = Field(pattern="^(passed|failed)$")
    environment: EnvironmentTarget = EnvironmentTarget.SANDBOX
    records_fetched: int = 0
    pages_traversed: int = 0
    rate_limit_retries: int = 0
    duration_ms: int = 0
    sample_users: list[NormalizedUserUsage] = Field(default_factory=list)
    telemetry_logs: list[dict[str, Any]] = Field(default_factory=list)


class ApiManifest(BaseModel):
    """Sanitized API specification extracted during Phase 3 doc intake."""

    app_name: str
    doc_url: str
    base_url: str
    allowed_hosts: list[str] = Field(default_factory=list)
    auth_scheme: str = "oauth2_bearer"
    required_scopes: list[str] = Field(default_factory=list)
    endpoints: list[str] = Field(default_factory=list)
    pagination_strategy: str = "cursor_next_page_token"
    rate_limit_header: str = "Retry-After"
    ssrf_verified: bool = True
    sanitized_notes: str = ""
    injection_patterns_stripped: int = 0


class IntegrationProject(BaseModel):
    """Top-level state object tracked across the 5-stage Studio workflow."""

    project_id: str
    app_name: str
    doc_url: str
    auth_preference: str = "oauth2_read_only"
    raw_spec_notes: str | None = None
    manifest: ApiManifest | None = None
    stage: IntegrationStage = IntegrationStage.INTAKE
    model_used: str = "pending_phase_4"
    modules: list[GeneratedModule] = Field(default_factory=list)
    safeguard_report: SafeguardReport | None = None
    sandbox_result: SandboxRunResult | None = None
    prod_approved_by: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PhaseMetadata(BaseModel):
    """Tracks incremental progress across the 5 assessment build phases."""

    phase: int
    name: str
    status: str
    deliverable_ref: str


class StudioHealthResponse(BaseModel):
    """Health & phase-readiness response for the Studio API."""

    service: str
    current_phase: int
    phases: list[PhaseMetadata]
    required_modules: list[ModuleType]
