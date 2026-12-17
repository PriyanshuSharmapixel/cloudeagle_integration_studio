"""Isolated mock Calendly v2 API for safe Sandbox dry-run verification."""

from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException, Query, Response

mock_calendly_app = FastAPI(title="Mock Calendly v2 Sandbox")

# Stateful counter per token/session key to simulate a deterministic 429 rate-limit once.
_REQUEST_COUNTER: dict[str, int] = {"memberships_calls": 0}

_PAGE_1_MEMBERS = [
    {
        "uri": "https://api.calendly.com/organization_memberships/mem_001",
        "role": "owner",
        "user": {
            "uri": "https://api.calendly.com/users/usr_001",
            "name": "Ava Chen",
            "email": "ava.chen@acme.io",
            "updated_at": "2026-12-15T10:15:00Z",
        },
    },
    {
        "uri": "https://api.calendly.com/organization_memberships/mem_002",
        "role": "admin",
        "user": {
            "uri": "https://api.calendly.com/users/usr_002",
            "name": "Liam Patel",
            "email": "liam.patel@acme.io",
            "updated_at": "2026-12-14T16:40:00Z",
        },
    },
]

_PAGE_2_MEMBERS = [
    {
        "uri": "https://api.calendly.com/organization_memberships/mem_003",
        "role": "user",
        "user": {
            "uri": "https://api.calendly.com/users/usr_003",
            "name": "Mark Diaz",
            "email": "mark.diaz@acme.io",
            "updated_at": "2026-08-03T09:00:00Z",
        },
    },
    {
        "uri": "https://api.calendly.com/organization_memberships/mem_004",
        "role": "user",
        "user": {
            "uri": "https://api.calendly.com/users/usr_004",
            "name": "Sofia Novak",
            "email": "sofia.novak@acme.io",
            "updated_at": "2026-12-16T11:20:00Z",
        },
    },
]

_USAGE_EVENTS = {
    "https://api.calendly.com/users/usr_001": 42,
    "https://api.calendly.com/users/usr_002": 19,
    "https://api.calendly.com/users/usr_003": 0,
    "https://api.calendly.com/users/usr_004": 27,
}


def reset_mock_calendly_state() -> None:
    """Reset deterministic 429 simulation counter between sandbox runs."""
    _REQUEST_COUNTER["memberships_calls"] = 0


def _require_bearer(authorization: str | None) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token")


@mock_calendly_app.get("/users/me")
def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    _require_bearer(authorization)
    return {
        "resource": {
            "uri": "https://api.calendly.com/users/usr_001",
            "name": "Ava Chen",
            "email": "ava.chen@acme.io",
            "current_organization": "https://api.calendly.com/organizations/org_acme_01",
        }
    }


@mock_calendly_app.get("/organization_memberships")
def list_organization_memberships(
    response: Response,
    authorization: str | None = Header(default=None),
    page_token: str | None = Query(default=None),
) -> dict:
    _require_bearer(authorization)
    _REQUEST_COUNTER["memberships_calls"] += 1

    # Simulate a realistic 429 Rate Limit on the very first call of a sandbox run.
    if _REQUEST_COUNTER["memberships_calls"] == 1 and page_token is None:
        response.status_code = 429
        response.headers["Retry-After"] = "0"
        return {"title": "Too Many Requests", "message": "Rate limit exceeded in sandbox simulation"}

    if page_token is None:
        return {
            "collection": _PAGE_1_MEMBERS,
            "pagination": {
                "count": len(_PAGE_1_MEMBERS),
                "next_page_token": "cursor_page_2",
            },
        }
    if page_token == "cursor_page_2":
        return {
            "collection": _PAGE_2_MEMBERS,
            "pagination": {
                "count": len(_PAGE_2_MEMBERS),
                "next_page_token": None,
            },
        }
    return {"collection": [], "pagination": {"count": 0, "next_page_token": None}}


@mock_calendly_app.get("/scheduled_events")
def list_scheduled_events(
    authorization: str | None = Header(default=None),
    user: str | None = Query(default=None),
) -> dict:
    _require_bearer(authorization)
    if user:
        count = _USAGE_EVENTS.get(user, 0)
        return {"collection": [{"uri": f"evt_{i}"} for i in range(count)], "pagination": {"count": count}}
    return {"collection": [], "pagination": {"count": 0}}
