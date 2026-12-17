# Phase 2: Figma UI/UX Specification & Design System (Deliverable 1)

## 1. Deliverable Overview & How to Open in Figma

The multi-screen vector design for **CloudEagle AI-Generated Integration Studio** is provided in [`figma/cloudeagle_studio_frames.svg`](../figma/cloudeagle_studio_frames.svg).
- **Direct Figma Import:** Drag and drop `cloudeagle_studio_frames.svg` onto any Figma canvas. Each of the 5 screens is grouped into a named top-level vector group (`Frame_1_API_Doc_Intake`, `Frame_2_Auth_Scopes`, `Frame_3_Code_Inspector`, `Frame_4_Safeguards_Sandbox`, `Frame_5_Prod_Promotion`) at `1180x660` desktop viewport proportions.
- **Interactive Live Preview:** The same 5-screen experience is implemented as a live web shell served by FastAPI at `http://127.0.0.1:8010/`.

---

## 2. UX Design Principles (Non-Developer Ergonomics)

Because CloudEagle's primary users are **IT Admins, Security Officers, FinOps Analysts, and CSMs**—not backend integration engineers—the interface avoids raw terminal workflows and replaces them with **progressive disclosure and visual trust signals**:

1. **5-Step Guided Stepper (Left Rail):** Anchors the user in a deterministic lifecycle (`Intake -> Auth -> Code -> Sandbox -> Production`) so they always know where they are and what gate blocks Production.
2. **Environment Banner (Top Right):** High-contrast pill switches color semantically (`Intake` = Sky Blue, `Sandbox Mode Active` = Amber, `Production Active` = Emerald) so a user never confuses a dry-run with live sync.
3. **Inspection Without Intimidation:** The 6 required modules (`API Client`, `Auth Setup`, `Users & Usage`, `Error Handling`, `Pagination`, `Logging`) appear as clean tabs with plain-English summaries, while Business/FinOps users can jump straight to the normalized **Users & Seat Usage Preview Table** in Step 4.
4. **Hard Visual Locks on Risky Actions:** The **Promote to Production** CTA stays locked until both the **AST Security Gate** and **Sandbox Dry-Run** return green `PASSED` badges.

---

## 3. Five-Screen User Journey

| Frame | Screen Name | Primary User Action | Key Trust / Governance Signal |
| --- | --- | --- | --- |
| **01** | **API Doc Intake & Auto-Discovery** | Paste vendor doc URL (e.g. Calendly v2) & choose Read-Only mode | Displays SSRF check + Prompt-Injection sanitization + discovered endpoints |
| **02** | **Auth & Least-Privilege Scopes** | Bind KMS vault secret alias & review permitted scopes | Explicit `[ALLOWED]` read scopes vs `[BLOCKED]` write/delete scopes |
| **03** | **6-Module AI Code Inspector** | Inspect synthesized Python modules across 6 tabs | Shows AI model badge, bounded SLA timeouts, and `GET`/`HEAD`-only guard |
| **04** | **Safeguards & Sandbox Dry-Run** | Run AST policy check + isolated sandbox test | Live redacted telemetry + Sample Users/Usage table highlighting idle licenses |
| **05** | **Production Promotion & Governance** | Human-in-the-loop sign-off & schedule daily sync | Audit trail, circuit-breaker threshold (`>5%` error auto-pause), Catalog publish CTA |

---

## 4. Design System Tokens

### Color Palette
- **Canvas Dark Chrome:** `#0B1220` (background), `#0F172A` (top bar / code editor)
- **Surface Light:** `#F8FAFC` (app frame), `#FFFFFF` (cards), `#F1F5F9` (left stepper rail)
- **Primary Brand Accent:** `#4F46E5` (Indigo 600) to `#0EA5E9` (Sky 500) gradient
- **Semantic Status:**
  - *Verified / Safe:* `#059669` / `#10B981` on `#ECFDF5`
  - *Sandbox / Warning:* `#D97706` / `#F59E0B` on `#FEF3C7`
  - *Blocked / Critical:* `#DC2626` / `#EF4444` on `#FEF2F2`

### Typography
- **UI Sans:** `Inter, Segoe UI, Arial, sans-serif` (22px Bold headings, 14px body, 12px uppercase micro-labels)
- **Code / Endpoints:** `Consolas, JetBrains Mono, monospace` (12–13px)
