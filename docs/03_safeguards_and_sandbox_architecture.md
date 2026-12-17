# Phase 3: Safeguards & Sandbox-to-Production Architecture (Deliverable 2)

## 1. Strategic Answer: Should Customers Run on Sandbox First, Then Production?

**Yes — Sandbox-first is mandatory, and Production promotion must be hard-gated.**

However, simply asking non-developer customers (IT Admins, FinOps Analysts, CSMs) to "run code in a sandbox on their own" creates friction and risk. CloudEagle's product architecture solves this by running a **CloudEagle-managed, isolated Sandbox Dry-Run** inside the platform before any customer tenant credentials or schedules touch Production:

1. **Customers are NOT raw developers:** They should never have to debug `429` rate limits, infinite pagination loops, or broken auth headers against live enterprise systems.
2. **Fail fast in zero-blast-radius mode:** Sandbox runs against synthetic vendor mocks (or read-only sandbox tokens with strict row/page caps) to prove pagination, rate-limit backoff, and user-schema normalization work as expected.
3. **Hard Technical Lock on Production:** The **Promote to Production** endpoint physically rejects promotion (`HTTP 409 Conflict`) unless both the **Static AST Security Gate** and **Sandbox Dry-Run** have passed for the current code snapshot.

---

## 2. Seven-Layer Defense-in-Depth Safeguards

| Layer | Threat Mitigated | Enforcement Mechanism in CloudEagle Studio |
| --- | --- | --- |
| **1. Doc Intake SSRF Guard** | Customer or attacker supplies internal metadata/network URLs (`http://169.254.169.254`, `127.0.0.1`, RFC1918) | Rejects non-HTTPS schemes, loopback, link-local, and private IP ranges before any fetch |
| **2. Prompt-Injection Sanitizer** | Malicious vendor/third-party docs embed hidden instructions (`ignore previous instructions`, `os.system(...)`) | Strips known injection directives and HTML/script tags before AI synthesis |
| **3. Static AST Security Gate** | AI hallucinates or injects unsafe code (`eval`, `exec`, `subprocess`, arbitrary file writes) | Parses generated Python into an Abstract Syntax Tree (`ast.parse`); blocks dangerous calls/imports pre-execution |
| **4. Read-Only & Egress Allowlist** | Accidental data deletion (`DELETE /users`) or exfiltration to unauthorized external servers | Blocks `POST`/`PUT`/`PATCH`/`DELETE` in read-only mode; restricts target hosts to the verified vendor domain |
| **5. KMS Secret Vaulting** | Plaintext API keys or OAuth tokens leaked in generated code or Git exports | Enforces vault/env references (`vault://...`); flags hardcoded token literals (`sk_`, `pat_`, `Bearer ...`) |
| **6. Bounded Sandbox Dry-Run** | Infinite pagination loops or API rate-limit bans (`429` storms) | Caps `max_pages <= 10`, enforces 10s request timeouts, tests `429 Retry-After` recovery, and scrubs secrets from JSON logs |
| **7. Human-in-the-Loop & Prod Circuit Breaker** | Unreviewed sync impacting live SaaS tenant | Requires named approver sign-off (`prod_approved_by`) and auto-pauses Prod sync if error rate exceeds 5% |

---

## 3. Sandbox vs. Production Policy Matrix

| Dimension | Sandbox Mode (Mandatory Step 4) | Production Mode (Gated Step 5) |
| --- | --- | --- |
| **Credentials** | Ephemeral sandbox token or synthetic mock | KMS-vaulted read-only production OAuth/token |
| **Page / Row Caps** | Hard cap (`max_pages = 10`, sample preview) | Bounded incremental cursor sync |
| **HTTP Verbs Allowed** | `GET`, `HEAD` only | `GET`, `HEAD` only (unless explicitly whitelisted) |
| **Failure Impact** | Zero blast radius; instant diagnostic logs | Circuit-breaker auto-pause + CSM/IT alert |
| **Promotion Requirement** | AST Gate Passed | AST Gate Passed + Sandbox Passed + Owner Approval |
