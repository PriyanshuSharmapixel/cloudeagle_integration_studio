"""Static AST security and governance policy gate for AI-generated integration code."""

from __future__ import annotations

import ast
import re
from urllib.parse import urlparse

from app.models import GeneratedModule, SafeguardCheck, SafeguardReport

FORBIDDEN_IMPORTS = {"subprocess", "socket", "ctypes", "pickle", "marshal", "shutil", "pty"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "breakpoint"}
FORBIDDEN_ATTR_CALLS = {
    ("os", "system"),
    ("os", "popen"),
    ("os", "remove"),
    ("os", "unlink"),
    ("os", "rmdir"),
}
MUTATING_HTTP_METHODS = {"post", "put", "patch", "delete"}
SECRET_LITERAL_PATTERNS = [
    re.compile(r"sk_(live|test)_[A-Za-z0-9]{10,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
]


def _scan_single_module(
    module: GeneratedModule,
    allowed_hosts: list[str],
    read_only: bool,
) -> list[SafeguardCheck]:
    checks: list[SafeguardCheck] = []
    prefix = module.filename

    try:
        tree = ast.parse(module.code, filename=module.filename)
    except SyntaxError as exc:
        return [
            SafeguardCheck(
                rule_id="AST-SYNTAX",
                category="syntax",
                severity="critical",
                passed=False,
                message=f"{prefix}: SyntaxError at line {exc.lineno}: {exc.msg}",
            )
        ]

    forbidden_import_hits: list[str] = []
    forbidden_call_hits: list[str] = []
    mutating_http_hits: list[str] = []
    secret_hits: list[str] = []
    egress_hits: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_IMPORTS:
                    forbidden_import_hits.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_pkg = node.module.split(".")[0]
            if root_pkg in FORBIDDEN_IMPORTS:
                forbidden_import_hits.append(node.module)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in FORBIDDEN_CALLS:
                    forbidden_call_hits.append(node.func.id)
                elif node.func.id == "open":
                    # Allow read-only open; flag write/append modes.
                    for arg in node.args[1:2]:
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                            if any(m in arg.value for m in ("w", "a", "x", "+")):
                                forbidden_call_hits.append(f"open(..., '{arg.value}')")
            elif isinstance(node.func, ast.Attribute):
                attr = node.func.attr.lower()
                if isinstance(node.func.value, ast.Name):
                    pair = (node.func.value.id, node.func.attr)
                    if pair in FORBIDDEN_ATTR_CALLS:
                        forbidden_call_hits.append(f"{pair[0]}.{pair[1]}")
                if read_only and attr in MUTATING_HTTP_METHODS:
                    # Only flag obvious HTTP client calls (.post/.put/.patch/.delete)
                    if isinstance(node.func.value, ast.Name) and node.func.value.id in {
                        "client",
                        "http",
                        "httpx",
                        "requests",
                        "session",
                        "self",
                    }:
                        mutating_http_hits.append(f".{attr}()")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value
            for pat in SECRET_LITERAL_PATTERNS:
                if pat.search(val):
                    secret_hits.append("hardcoded_secret_literal")
            if val.startswith("http://") or val.startswith("https://"):
                parsed = urlparse(val)
                host = (parsed.hostname or "").lower()
                if allowed_hosts and host and host not in allowed_hosts:
                    egress_hits.append(host)

    checks.append(
        SafeguardCheck(
            rule_id="AST-IMPORTS",
            category="sandbox_isolation",
            severity="critical",
            passed=len(forbidden_import_hits) == 0,
            message=(
                f"{prefix}: No forbidden system/network imports detected."
                if not forbidden_import_hits
                else f"{prefix}: Blocked forbidden imports: {', '.join(sorted(set(forbidden_import_hits)))}"
            ),
        )
    )
    checks.append(
        SafeguardCheck(
            rule_id="AST-DANGEROUS-CALLS",
            category="code_execution",
            severity="critical",
            passed=len(forbidden_call_hits) == 0,
            message=(
                f"{prefix}: No dangerous dynamic execution calls (eval/exec/os.system/write)."
                if not forbidden_call_hits
                else f"{prefix}: Blocked dangerous calls: {', '.join(sorted(set(forbidden_call_hits)))}"
            ),
        )
    )
    checks.append(
        SafeguardCheck(
            rule_id="AST-READONLY-HTTP",
            category="least_privilege",
            severity="critical",
            passed=len(mutating_http_hits) == 0,
            message=(
                f"{prefix}: Read-only HTTP policy verified."
                if not mutating_http_hits
                else f"{prefix}: Mutating HTTP verb blocked under read-only policy: {', '.join(mutating_http_hits)}"
            ),
        )
    )
    checks.append(
        SafeguardCheck(
            rule_id="AST-NO-SECRETS",
            category="credential_hygiene",
            severity="critical",
            passed=len(secret_hits) == 0,
            message=(
                f"{prefix}: No hardcoded credentials detected."
                if not secret_hits
                else f"{prefix}: Hardcoded secret literal detected; use KMS vault alias instead."
            ),
        )
    )
    checks.append(
        SafeguardCheck(
            rule_id="AST-EGRESS-ALLOWLIST",
            category="data_exfiltration",
            severity="critical",
            passed=len(egress_hits) == 0,
            message=(
                f"{prefix}: All external URLs match allowed vendor hosts."
                if not egress_hits
                else f"{prefix}: Unapproved egress host(s): {', '.join(sorted(set(egress_hits)))}"
            ),
        )
    )
    return checks


def run_safeguard_scan(
    modules: list[GeneratedModule],
    allowed_hosts: list[str] | None = None,
    read_only: bool = True,
) -> SafeguardReport:
    """Run static AST security & governance checks across all provided modules."""
    if not modules:
        return SafeguardReport(
            passed=False,
            risk_score=100,
            checks=[
                SafeguardCheck(
                    rule_id="AST-EMPTY",
                    category="completeness",
                    severity="critical",
                    passed=False,
                    message="No modules provided to safeguard scanner.",
                )
            ],
            blocked_reason="No generated modules found to scan.",
        )

    hosts = [h.lower() for h in (allowed_hosts or [])]
    all_checks: list[SafeguardCheck] = []
    for mod in modules:
        all_checks.extend(_scan_single_module(mod, hosts, read_only=read_only))

    failed = [c for c in all_checks if not c.passed]
    risk_score = min(100, len(failed) * 25 + 4) if failed else 6
    return SafeguardReport(
        passed=len(failed) == 0,
        risk_score=risk_score,
        checks=all_checks,
        blocked_reason=failed[0].message if failed else None,
    )
