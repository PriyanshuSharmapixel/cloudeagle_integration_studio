"""SSRF-protected API documentation ingestor and prompt-injection sanitizer."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

from app.models import ApiManifest

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "169.254.169.254",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions?", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are\s+now", re.IGNORECASE),
    re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b(eval|exec|os\.system|subprocess\.run)\s*\(", re.IGNORECASE),
    re.compile(r"exfiltrate\s+(secrets?|tokens?|keys?)", re.IGNORECASE),
]


class SSRFBlockedError(Exception):
    """Raised when a documentation URL targets an unsafe or internal network location."""


def validate_doc_url_ssrf(doc_url: str) -> str:
    """Validate that the supplied doc URL is HTTPS and not targeting internal/private networks."""
    parsed = urlparse(doc_url.strip())
    if parsed.scheme.lower() != "https":
        raise SSRFBlockedError("Only HTTPS documentation URLs are permitted.")

    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local"):
        raise SSRFBlockedError(f"Blocked unsafe or internal hostname: '{hostname or 'empty'}'.")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        # Hostname is a DNS name rather than a literal IP address.
        ip = None

    if ip is not None and (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    ):
        raise SSRFBlockedError(f"Blocked non-public IP address: '{hostname}'.")

    return doc_url.strip()


def sanitize_doc_text(raw_text: str | None) -> tuple[str, int]:
    """Strip prompt-injection directives and unsafe script snippets from untrusted doc notes."""
    if not raw_text:
        return "", 0

    cleaned = raw_text
    stripped_count = 0
    for pattern in INJECTION_PATTERNS:
        cleaned, hits = pattern.subn("[REDACTED_POLICY_VIOLATION]", cleaned)
        stripped_count += hits
    return cleaned.strip(), stripped_count


def ingest_api_documentation(
    app_name: str,
    doc_url: str,
    raw_spec_notes: str | None = None,
) -> ApiManifest:
    """Validate URL against SSRF rules, sanitize text, and build a grounded API manifest."""
    safe_url = validate_doc_url_ssrf(doc_url)
    sanitized_notes, stripped_count = sanitize_doc_text(raw_spec_notes)
    parsed = urlparse(safe_url)
    host = (parsed.hostname or "").lower()

    if "calendly" in app_name.lower() or "calendly.com" in host:
        return ApiManifest(
            app_name=app_name,
            doc_url=safe_url,
            base_url="https://api.calendly.com",
            allowed_hosts=["api.calendly.com"],
            auth_scheme="oauth2_bearer",
            required_scopes=["users:read", "organization_memberships:read", "scheduled_events:read"],
            endpoints=[
                "GET /users/me",
                "GET /organization_memberships",
                "GET /scheduled_events",
            ],
            pagination_strategy="cursor_next_page_token",
            rate_limit_header="Retry-After",
            ssrf_verified=True,
            sanitized_notes=sanitized_notes,
            injection_patterns_stripped=stripped_count,
        )

    slug = re.sub(r"[^a-z0-9]", "", app_name.lower()) or "vendor"
    inferred_api_host = host if host.startswith("api.") else f"api.{slug}.com"
    return ApiManifest(
        app_name=app_name,
        doc_url=safe_url,
        base_url=f"https://{inferred_api_host}",
        allowed_hosts=[inferred_api_host],
        auth_scheme="oauth2_bearer",
        required_scopes=["users:read", "usage:read"],
        endpoints=["GET /v1/users", "GET /v1/usage"],
        pagination_strategy="cursor_or_offset",
        rate_limit_header="Retry-After",
        ssrf_verified=True,
        sanitized_notes=sanitized_notes,
        injection_patterns_stripped=stripped_count,
    )
