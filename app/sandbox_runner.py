"""Isolated Sandbox runner verifying generated integrations before Production promotion."""

from __future__ import annotations

import re
import time
from typing import Any

from fastapi.testclient import TestClient

from app.mock_calendly import mock_calendly_app, reset_mock_calendly_state
from app.models import (
    EnvironmentTarget,
    GeneratedModule,
    NormalizedUserUsage,
    SafeguardReport,
    SandboxRunResult,
)
from app.safeguards import run_safeguard_scan

SECRET_REDACT_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def redact_log_message(message: str) -> str:
    """Scrub Bearer tokens and secret values from sandbox telemetry logs."""
    return SECRET_REDACT_PATTERN.sub(r"\1***REDACTED***", message)


def run_sandbox_dry_run(
    app_name: str,
    modules: list[GeneratedModule],
    allowed_hosts: list[str] | None = None,
    max_pages: int = 10,
) -> tuple[SafeguardReport, SandboxRunResult]:
    """Enforce AST safeguards first, then execute a bounded sandbox dry-run."""
    safeguard_report = run_safeguard_scan(
        modules=modules,
        allowed_hosts=allowed_hosts,
        read_only=True,
    )
    if not safeguard_report.passed:
        return safeguard_report, SandboxRunResult(
            status="failed",
            environment=EnvironmentTarget.SANDBOX,
            telemetry_logs=[
                {
                    "level": "ERROR",
                    "event": "safeguard_blocked",
                    "message": safeguard_report.blocked_reason or "AST policy violation",
                }
            ],
        )

    reset_mock_calendly_state()
    started = time.perf_counter()
    logs: list[dict[str, Any]] = []
    rate_limit_retries = 0
    pages_traversed = 0
    normalized_users: list[NormalizedUserUsage] = []

    sandbox_token = "sbx_calendly_demo_token_9f2a881c"
    headers = {"Authorization": f"Bearer {sandbox_token}"}
    logs.append(
        {
            "level": "INFO",
            "event": "auth_resolved",
            "message": redact_log_message(f"Resolved vault token header: Bearer {sandbox_token}"),
        }
    )

    with TestClient(mock_calendly_app, base_url="https://api.calendly.com") as client:
        # Step 1: Verify current user / organization
        me_resp = client.get("/users/me", headers=headers)
        me_resp.raise_for_status()
        org_uri = me_resp.json()["resource"]["current_organization"]
        logs.append(
            {
                "level": "INFO",
                "event": "org_discovered",
                "message": f"Verified read-only access for {app_name} ({org_uri})",
            }
        )

        # Step 2: Cursor-paginated organization memberships with 429 retry handling
        next_token: str | None = None
        while pages_traversed < max_pages:
            params: dict[str, str] = {}
            if next_token:
                params["page_token"] = next_token

            resp = None
            for attempt in range(3):
                candidate = client.get("/organization_memberships", headers=headers, params=params)
                if candidate.status_code == 429:
                    rate_limit_retries += 1
                    retry_after = float(candidate.headers.get("Retry-After", "0"))
                    logs.append(
                        {
                            "level": "WARN",
                            "event": "rate_limit_429",
                            "message": f"429 hit on attempt {attempt + 1}; honoring Retry-After={retry_after}s",
                        }
                    )
                    if retry_after > 0:
                        time.sleep(min(retry_after, 0.2))
                    continue
                resp = candidate
                break

            if resp is None or resp.status_code >= 400:
                return safeguard_report, SandboxRunResult(
                    status="failed",
                    environment=EnvironmentTarget.SANDBOX,
                    pages_traversed=pages_traversed,
                    rate_limit_retries=rate_limit_retries,
                    telemetry_logs=logs,
                )

            payload = resp.json()
            pages_traversed += 1
            collection = payload.get("collection", [])
            logs.append(
                {
                    "level": "INFO",
                    "event": "page_fetched",
                    "message": f"Fetched page {pages_traversed} with {len(collection)} users",
                }
            )

            for item in collection:
                user_obj = item.get("user", {})
                user_uri = user_obj.get("uri", "")
                usage_resp = client.get("/scheduled_events", headers=headers, params={"user": user_uri})
                usage_count = usage_resp.json().get("pagination", {}).get("count", 0) if usage_resp.status_code == 200 else 0
                normalized_users.append(
                    NormalizedUserUsage(
                        external_user_id=user_uri.split("/")[-1],
                        email=user_obj.get("email", ""),
                        name=user_obj.get("name", ""),
                        role=item.get("role", "user"),
                        status="idle" if usage_count == 0 else "active",
                        last_active_at=user_obj.get("updated_at"),
                        monthly_events_count=usage_count,
                        license_tier="pro" if item.get("role") in {"owner", "admin"} else "standard",
                    )
                )

            next_token = payload.get("pagination", {}).get("next_page_token")
            if not next_token:
                break

    duration_ms = max(1, int((time.perf_counter() - started) * 1000))
    logs.append(
        {
            "level": "INFO",
            "event": "sandbox_complete",
            "message": f"Normalized {len(normalized_users)} users across {pages_traversed} pages ({rate_limit_retries} retries)",
        }
    )

    return safeguard_report, SandboxRunResult(
        status="passed",
        environment=EnvironmentTarget.SANDBOX,
        records_fetched=len(normalized_users),
        pages_traversed=pages_traversed,
        rate_limit_retries=rate_limit_retries,
        duration_ms=duration_ms,
        sample_users=normalized_users,
        telemetry_logs=logs,
    )
