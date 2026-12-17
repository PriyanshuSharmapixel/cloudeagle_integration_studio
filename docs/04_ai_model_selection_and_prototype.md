# Phase 4: AI Model Selection & 6-Module Code Generation Prototype (Deliverable 3)

## 1. Model Selection Strategy: Tiered Gemini 4 Routing

Rather than sending every step to a single expensive frontier model, CloudEagle AI Integration Studio uses **role-based model routing** over the **`google-genai` Interactions API** (`client.interactions.create`) with strict **JSON Schema `response_format`** outputs:

| Pipeline Stage | Selected Model | Context Window | Why This Model? |
| --- | --- | --- | --- |
| **1. API Doc Parsing & Manifest Extraction** | `gemini-4-hydrogen` | 1M tokens | Fast, balanced multimodal/agentic model; ingests entire OpenAPI/Swagger specs or developer doc portals in one pass without lossy chunking. |
| **2. Primary 6-Module Code Synthesis** | `gemini-4-argon` | 1M tokens | Efficient frontier reasoning model purpose-built for interactive coding and fast production loops; balances code accuracy, latency, and unit economics. |
| **3. Complex Auth / Self-Healing Escalation** | `gemini-4-carbon` | 1M tokens | Strongest frontier coding & security auditing model; invoked only when a vendor uses non-standard HMAC/GraphQL auth or when Sandbox/AST feedback triggers automated repair. |
| **4. High-Throughput Triage / Classification** | `gemini-3.5-flash-lite` | 1M tokens | Ultra-low-cost, low-latency classification (e.g., detecting pagination style or rate-limit headers). |

### Why Gemini 4 + Interactions API?
1. **1M Token Context Window:** Vendor API docs (like Calendly's developer portal or multi-MB OpenAPI YAML files) fit completely in context, preventing hallucinated endpoint paths.
2. **Schema-Enforced Structured Output:** Using `response_format={"type": "text", "mime_type": "application/json", "schema": ...}` guarantees all 6 required modules (`api_client`, `auth_setup`, `users_usage`, `error_handling`, `pagination`, `logging`) are returned as parseable, typed artifacts.
3. **Stateful Iteration (`previous_interaction_id`):** When a customer asks to map an extra seat attribute or adjust sync filters, the studio continues the interaction without re-sending the entire API spec.
4. **Deterministic Fallback:** When `GEMINI_API_KEY` is absent (offline demos or CI tests), `app/generator.py` seamlessly routes to `deterministic_demo` mode so every endpoint and sandbox test remains 100% functional.

---

## 2. The 6 Synthesized Integration Modules

For any target SaaS application (demonstrated with **Calendly API v2**: `https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer`), the generator produces six decoupled, AST-clean Python files:

1. **`api_client.py` (API Client):** Typed HTTP client enforcing `BASE_URL`, 10s SLA timeout, and `GET`/`HEAD`-only read-only policy.
2. **`auth_setup.py` (Auth Setup):** KMS vault alias resolver (`vault://...`) and Bearer header builder with zero hardcoded credentials.
3. **`users_usage.py` (Users & Usage Retrieval):** Pulls `/users/me`, `/organization_memberships`, and `/scheduled_events` (for Calendly) and maps them into CloudEagle's canonical `NormalizedUserUsage` schema (`active` vs. `idle` seat detection).
4. **`error_handling.py` (Error Handling):** Exponential backoff with jitter, honors `429 Retry-After` headers, and fails fast on non-retryable `401`/`403`/`404` responses.
5. **`pagination.py` (Pagination):** Cursor-based `next_page_token` (or offset) traversal guarded by a strict `max_pages` safety cap.
6. **`logging_config.py` (Logging):** Structured JSON telemetry with automatic regex scrubbing of `Bearer` tokens and API keys.
