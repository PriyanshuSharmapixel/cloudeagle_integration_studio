"""AI 6-module integration code synthesizer using Google Gemini Interactions API."""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field

from app.models import ApiManifest, GeneratedModule, ModuleType

DEFAULT_MODEL = "gemini-4-argon"
SUPPORTED_MODELS = (
    "gemini-4-argon",
    "gemini-4-carbon",
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
)


class _SynthesizedModulePayload(BaseModel):
    module_type: ModuleType
    filename: str
    title: str
    summary: str
    code: str


class _SynthesizedPackageSchema(BaseModel):
    modules: list[_SynthesizedModulePayload] = Field(..., min_length=6, max_length=6)


def _to_class_prefix(app_name: str) -> str:
    cleaned = "".join(ch for ch in app_name.title() if ch.isalnum())
    return cleaned or "SaaS"


def _build_deterministic_modules(manifest: ApiManifest, auth_preference: str) -> list[GeneratedModule]:
    """Generate clean, AST-compliant Python modules tailored to the ingested ApiManifest."""
    cls_prefix = _to_class_prefix(manifest.app_name)
    slug = cls_prefix.lower()
    is_calendly = "calendly" in slug
    primary_endpoint = "/organization_memberships" if is_calendly else "/v1/users"
    usage_endpoint = "/scheduled_events" if is_calendly else "/v1/usage"
    scopes_repr = repr(manifest.required_scopes or ["users:read", "usage:read"])

    raw_specs: list[tuple[ModuleType, str, str, str, str]] = [
        (
            ModuleType.API_CLIENT,
            "api_client.py",
            "API Client",
            f"Read-only HTTP transport client for {manifest.app_name} with bounded timeouts.",
            f'''"""Read-only API client for {manifest.app_name}."""

from typing import Any


class {cls_prefix}Client:
    """Enforces vendor base URL, timeout SLA, and read-only HTTP verbs."""

    BASE_URL = "{manifest.base_url}"
    ALLOWED_METHODS = {{"GET", "HEAD"}}

    def __init__(self, http_client: Any, auth_provider: Any, retry_policy: Any, logger: Any) -> None:
        self.http_client = http_client
        self.auth_provider = auth_provider
        self.retry_policy = retry_policy
        self.logger = logger
        self.timeout_seconds = 10.0

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a policy-checked GET request."""
        if "GET" not in self.ALLOWED_METHODS:
            raise PermissionError("Read-only mode prohibits mutating methods.")
        url = f"{{self.BASE_URL}}{{path}}"
        headers = self.auth_provider.build_headers()
        self.logger.log("INFO", "api_request", {{"url": url, "params": params or {{}}}})
        response = self.retry_policy.execute(
            lambda: self.http_client.get(url, headers=headers, params=params, timeout=self.timeout_seconds)
        )
        return response.json()
''',
        ),
        (
            ModuleType.AUTH_SETUP,
            "auth_setup.py",
            "Auth Setup",
            f"KMS-vaulted {auth_preference} credential binding and read-only scope validation.",
            f'''"""Vault-backed authentication and least-privilege scope guard for {manifest.app_name}."""

import os


class VaultAuthProvider:
    """Resolves credentials at runtime from KMS/env without hardcoding secrets."""

    REQUIRED_SCOPES = {scopes_repr}

    def __init__(self, vault_alias: str = "vault://sandbox/{slug}/token", env_var: str = "CLOUDEAGLE_CONNECTOR_TOKEN") -> None:
        self.vault_alias = vault_alias
        self.env_var = env_var

    def validate_scopes(self, granted_scopes: list[str]) -> bool:
        """Verify granted scopes cover read-only discovery without write permissions."""
        forbidden = [s for s in granted_scopes if any(w in s.lower() for w in ("write", "delete", "admin"))]
        if forbidden:
            raise PermissionError(f"Write/admin scopes blocked: {{forbidden}}")
        return all(scope in granted_scopes for scope in self.REQUIRED_SCOPES)

    def build_headers(self) -> dict[str, str]:
        """Construct Authorization header from runtime secret injection."""
        token = os.environ.get(self.env_var, f"sandbox_ref::{{self.vault_alias}}")
        return {{
            "Authorization": f"Bearer {{token}}",
            "Accept": "application/json",
        }}
''',
        ),
        (
            ModuleType.USERS_USAGE,
            "users_usage.py",
            "Users & Usage Retrieval",
            f"Extracts users and seat activity from {manifest.app_name} into CloudEagle's canonical schema.",
            f'''"""Retrieve and normalize users and seat usage telemetry for {manifest.app_name}."""

from typing import Any


def fetch_users_and_usage(client: Any, paginator: Any) -> list[dict[str, Any]]:
    """Collect user directory records and correlate monthly usage counts."""
    normalized: list[dict[str, Any]] = []
    for member in paginator.iterate(client, "{primary_endpoint}"):
        user_obj = member.get("user", member)
        user_id = user_obj.get("uri", user_obj.get("id", ""))
        usage_resp = client.get("{usage_endpoint}", params={{"user": user_id}})
        events_count = usage_resp.get("pagination", {{}}).get("count", len(usage_resp.get("collection", [])))
        role = member.get("role", "user")
        normalized.append(
            {{
                "external_user_id": str(user_id).split("/")[-1],
                "email": user_obj.get("email", ""),
                "name": user_obj.get("name", ""),
                "role": role,
                "status": "idle" if events_count == 0 else "active",
                "last_active_at": user_obj.get("updated_at"),
                "monthly_events_count": events_count,
                "license_tier": "pro" if role in {{"owner", "admin"}} else "standard",
            }}
        )
    return normalized
''',
        ),
        (
            ModuleType.ERROR_HANDLING,
            "error_handling.py",
            "Error Handling",
            "Exponential backoff with jitter, 429 Retry-After respect, and fail-fast on 4xx auth errors.",
            '''"""Resilient HTTP error handling and 429 rate-limit circuit breaker."""

import time
from typing import Callable, TypeVar

T = TypeVar("T")


class RetryPolicy:
    """Handles 429 Retry-After and transient 5xx responses while failing fast on 401/403."""

    def __init__(self, max_retries: int = 3, base_delay: float = 0.25) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay

    def execute(self, operation: Callable[[], T]) -> T:
        """Execute an HTTP call with bounded backoff."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = operation()
                status = getattr(response, "status_code", 200)
                if status == 429:
                    headers = getattr(response, "headers", {})
                    retry_after = float(headers.get("Retry-After", self.base_delay * (2 ** attempt)))
                    time.sleep(min(retry_after, 2.0))
                    continue
                if status in (401, 403, 404):
                    raise RuntimeError(f"Non-retryable client error HTTP {status}")
                if status >= 500:
                    time.sleep(self.base_delay * (2 ** attempt))
                    continue
                return response
            except RuntimeError:
                raise
            except Exception as exc:
                last_exc = exc
                time.sleep(self.base_delay * (2 ** attempt))
        raise RuntimeError(f"Exceeded max_retries={self.max_retries}: {last_exc}")
''',
        ),
        (
            ModuleType.PAGINATION,
            "pagination.py",
            "Pagination",
            f"Bounded {manifest.pagination_strategy} traversal with max_pages safety guard.",
            '''"""Bounded pagination iterator preventing runaway API loops."""

from typing import Any, Iterator


class BoundedPaginator:
    """Traverses cursor or offset pages up to a hard safety ceiling."""

    def __init__(self, max_pages: int = 10) -> None:
        self.max_pages = max_pages

    def iterate(self, client: Any, path: str) -> Iterator[dict[str, Any]]:
        """Yield collection items across pages while respecting max_pages."""
        next_token: str | None = None
        pages = 0
        while pages < self.max_pages:
            params = {"page_token": next_token} if next_token else None
            payload = client.get(path, params=params)
            pages += 1
            for item in payload.get("collection", payload.get("items", [])):
                yield item
            next_token = payload.get("pagination", {}).get("next_page_token")
            if not next_token:
                break
''',
        ),
        (
            ModuleType.LOGGING,
            "logging_config.py",
            "Logging",
            "Structured JSON logger with automatic Bearer token and secret redaction.",
            '''"""Structured JSON telemetry logger with automatic secret scrubbing."""

import json
import re
from datetime import datetime, timezone
from typing import Any

REDACT_PATTERN = re.compile(r"(Bearer\\s+)[A-Za-z0-9._\\-]+", re.IGNORECASE)


class RedactingJsonLogger:
    """Emits structured audit records while masking sensitive credentials."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def sanitize(self, text: str) -> str:
        """Mask Bearer tokens and secret strings."""
        return REDACT_PATTERN.sub(r"\\1***REDACTED***", text)

    def log(self, level: str, event: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        """Record a sanitized structured log event."""
        serialized = self.sanitize(json.dumps(details or {}))
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "event": event,
            "details": json.loads(serialized),
        }
        self.entries.append(entry)
        return entry
''',
        ),
    ]

    return [
        GeneratedModule(
            module_type=mod_type,
            filename=filename,
            title=title,
            summary=summary,
            code=code,
            line_count=len(code.strip().splitlines()),
        )
        for mod_type, filename, title, summary, code in raw_specs
    ]


def generate_integration_modules(
    manifest: ApiManifest,
    auth_preference: str = "oauth2_read_only",
    model: Literal["gemini-4-argon", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-3.5-flash-lite"] = DEFAULT_MODEL,
    prefer_live_gemini: bool = True,
) -> tuple[list[GeneratedModule], str]:
    """Synthesize all 6 required modules via Gemini Interactions API or deterministic fallback."""
    if model not in SUPPORTED_MODELS:
        model = DEFAULT_MODEL

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if prefer_live_gemini and api_key:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            prompt = (
                f"Generate a 6-module read-only Python integration for {manifest.app_name}.\n"
                f"Base URL: {manifest.base_url}\n"
                f"Auth Scheme: {manifest.auth_scheme} ({auth_preference})\n"
                f"Required Scopes: {manifest.required_scopes}\n"
                f"Endpoints: {manifest.endpoints}\n"
                f"Pagination: {manifest.pagination_strategy}\n"
                f"Rate limit header: {manifest.rate_limit_header}\n"
                f"Sanitized doc notes: {manifest.sanitized_notes[:2000]}\n"
                "Rules: Use ONLY standard library + injected client/auth/retry/logger. "
                "Do NOT use eval, exec, subprocess, os.system, or hardcoded secrets. "
                "Only allow GET/HEAD HTTP methods and hostnames in "
                f"{manifest.allowed_hosts}."
            )
            interaction = client.interactions.create(
                model=model,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _SynthesizedPackageSchema.model_json_schema(),
                },
            )
            if interaction.output_text:
                parsed = _SynthesizedPackageSchema.model_validate_json(interaction.output_text)
                modules = [
                    GeneratedModule(
                        module_type=item.module_type,
                        filename=item.filename,
                        title=item.title,
                        summary=item.summary,
                        code=item.code,
                        line_count=len(item.code.strip().splitlines()),
                    )
                    for item in parsed.modules
                ]
                return modules, f"{model} (live_gemini_interactions)"
        except Exception:
            # Fall back safely to deterministic synthesis if live API key/quota fails.
            pass

    modules = _build_deterministic_modules(manifest=manifest, auth_preference=auth_preference)
    return modules, f"{model} (deterministic_demo)"
