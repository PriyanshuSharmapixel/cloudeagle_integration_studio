let activeProject = null;
let selectedModKey = "api_client";

function setActiveStep(stepNumber) {
  document.querySelectorAll(".step-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.step === String(stepNumber));
  });
  document.querySelectorAll(".step-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `step-${stepNumber}`);
  });
  updateHeaderBadge(stepNumber);
}

function updateHeaderBadge(stepNumber) {
  const badge = document.getElementById("env-badge");
  badge.className = "env-pill";
  if (activeProject && activeProject.stage === "prod_active") {
    badge.classList.add("env-prod");
    badge.textContent = "PRODUCTION ACTIVE";
  } else if (stepNumber === 4 || (activeProject && activeProject.stage === "sandbox_verified")) {
    badge.classList.add("env-sandbox");
    badge.textContent = "SANDBOX VERIFIED";
  } else {
    badge.classList.add("env-intake");
    badge.textContent = `Step ${stepNumber}/5 · ${activeProject ? activeProject.stage : "Intake"}`;
  }
}

function renderActiveProject() {
  const summaryEl = document.getElementById("active-project-summary");
  if (!activeProject) {
    summaryEl.textContent = "None selected yet. Complete Step 1 to start.";
    return;
  }
  summaryEl.innerHTML = `<strong>${activeProject.app_name}</strong><br/><span class="mono">${activeProject.project_id}</span><br/>Stage: <strong>${activeProject.stage}</strong>`;

  if (activeProject.manifest) {
    document.getElementById("manifest-preview-card").hidden = false;
    document.getElementById("manifest-details").innerHTML = `
      <div class="manifest-item"><strong>Base URL:</strong> <span class="mono">${activeProject.manifest.base_url}</span></div>
      <div class="manifest-item"><strong>Auth Scheme:</strong> ${activeProject.manifest.auth_scheme}</div>
      <div class="manifest-item"><strong>Endpoints:</strong> <span class="mono">${activeProject.manifest.endpoints.join(", ")}</span></div>
      <div class="manifest-item"><strong>Guards:</strong> SSRF=${activeProject.manifest.ssrf_verified} · Stripped Injections=${activeProject.manifest.injection_patterns_stripped}</div>
    `;

    document.getElementById("auth-scheme-val").textContent = activeProject.manifest.auth_scheme;
    const slug = activeProject.app_name.toLowerCase().replace(/[^a-z0-9]/g, "") || "vendor";
    document.getElementById("vault-alias-val").textContent = `vault://sandbox/${slug}/token`;
    document.getElementById("allowed-hosts-val").textContent = activeProject.manifest.allowed_hosts.join(", ");
    document.getElementById("scopes-container").innerHTML = activeProject.manifest.required_scopes
      .map((s) => `<div class="scope-pill pass">[ALLOWED] ${s}</div>`)
      .join("");
  }

  renderModuleCode(selectedModKey);
  renderSafeguardAndSandbox();
  renderProdSummary();
}

function renderModuleCode(modKey) {
  selectedModKey = modKey;
  document.querySelectorAll(".mod-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.mod === modKey);
  });
  const mod = activeProject?.modules?.find((m) => m.module_type === modKey);
  if (!mod) {
    document.getElementById("code-filename").textContent = `${modKey}.py`;
    document.getElementById("code-model-badge").textContent = "Not yet generated";
    document.getElementById("code-summary").textContent = "Click 'Generate 6-Module Integration' in Step 2.";
    document.getElementById("code-preview").textContent = "";
    return;
  }
  document.getElementById("code-filename").textContent = `${mod.filename} (${mod.line_count} lines)`;
  document.getElementById("code-model-badge").textContent = `Model: ${activeProject.model_used}`;
  document.getElementById("code-summary").textContent = mod.summary;
  document.getElementById("code-preview").textContent = mod.code;
}

function renderSafeguardAndSandbox() {
  const report = activeProject?.safeguard_report;
  const sbx = activeProject?.sandbox_result;
  const astTitle = document.getElementById("ast-summary-title");
  const astList = document.getElementById("ast-checks-list");
  if (!report) {
    astTitle.textContent = "AST Static Security Gate";
    astList.innerHTML = "<li>Run AST Safeguards &amp; Sandbox Dry-Run from Step 3.</li>";
  } else {
    astTitle.textContent = `AST Gate: ${report.passed ? "PASSED" : "BLOCKED"} (Risk ${report.risk_score}/100)`;
    astList.innerHTML = report.checks
      .slice(0, 12)
      .map((c) => `<li class="${c.passed ? "pass-item" : "fail-item"}">[${c.passed ? "PASS" : "FAIL"}] ${c.message}</li>`)
      .join("");
  }

  const logsPre = document.getElementById("sandbox-logs-pre");
  const tbody = document.getElementById("sandbox-users-tbody");
  if (!sbx) {
    logsPre.textContent = "Waiting for sandbox execution...";
    tbody.innerHTML = '<tr><td colspan="6">No sandbox data yet.</td></tr>';
  } else {
    logsPre.textContent = sbx.telemetry_logs
      .map((l) => `${l.level.padEnd(5)} [${l.event}] ${l.message}`)
      .join("\n");
    tbody.innerHTML = sbx.sample_users
      .map(
        (u) => `
        <tr>
          <td>${u.name}</td>
          <td class="mono">${u.email}</td>
          <td>${u.role}</td>
          <td>${u.license_tier}</td>
          <td><strong>${u.monthly_events_count}</strong></td>
          <td><span class="status-pill ${u.status}">${u.status}</span></td>
        </tr>`
      )
      .join("");
  }
}

function renderProdSummary() {
  const sbx = activeProject?.sandbox_result;
  document.getElementById("prod-users-kpi").textContent = sbx ? String(sbx.records_fetched) : "—";
  const idleCount = sbx ? sbx.sample_users.filter((u) => u.status === "idle").length : null;
  document.getElementById("prod-idle-kpi").textContent = idleCount !== null ? String(idleCount) : "—";
  document.getElementById("prod-stage-kpi").textContent = activeProject ? activeProject.stage : "Pending";
}

async function refreshHealth() {
  try {
    const resp = await fetch("/api/health");
    const data = await resp.json();
    const doneCount = data.phases.filter((p) => p.status === "completed").length;
    document.getElementById("phase-status-text").textContent =
      `Phase ${data.current_phase}/5 (${doneCount} completed) · ${data.required_modules.length} module contracts`;
  } catch {
    document.getElementById("phase-status-text").textContent = "Unable to reach /api/health";
  }
}

async function refreshProjects() {
  const container = document.getElementById("projects-list");
  const resp = await fetch("/api/projects");
  const projects = await resp.json();
  if (!projects.length) {
    container.textContent = "No projects registered yet.";
    return;
  }
  container.innerHTML = projects
    .map(
      (p) => `
      <div class="project-row">
        <div>
          <strong>${p.app_name}</strong>
          <div class="mono">${p.doc_url}</div>
        </div>
        <button type="button" class="btn-outline select-proj-btn" data-pid="${p.project_id}" style="color:#0f172a;border-color:#94a3b8;">
          ${p.project_id} · ${p.stage}
        </button>
      </div>`
    )
    .join("");

  container.querySelectorAll(".select-proj-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const r = await fetch(`/api/projects/${btn.dataset.pid}`);
      if (r.ok) {
        activeProject = await r.json();
        renderActiveProject();
        setActiveStep(2);
      }
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".step-btn").forEach((btn) => {
    btn.addEventListener("click", () => setActiveStep(Number(btn.dataset.step)));
  });

  document.querySelectorAll(".next-step-btn").forEach((btn) => {
    btn.addEventListener("click", () => setActiveStep(Number(btn.dataset.next)));
  });

  document.querySelectorAll(".mod-tab").forEach((tab) => {
    tab.addEventListener("click", () => renderModuleCode(tab.dataset.mod));
  });

  document.getElementById("intake-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const feedback = document.getElementById("intake-feedback");
    feedback.textContent = "Analyzing docs & checking SSRF...";
    const payload = {
      app_name: document.getElementById("app-name").value,
      doc_url: document.getElementById("doc-url").value,
      auth_preference: document.getElementById("auth-pref").value,
      raw_spec_notes: document.getElementById("raw-spec-notes").value || null,
    };
    const resp = await fetch("/api/projects/intake", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (resp.ok) {
      activeProject = await resp.json();
      feedback.textContent = `Registered ${activeProject.project_id}`;
      renderActiveProject();
      await refreshProjects();
      setActiveStep(2);
    } else {
      const err = await resp.json();
      feedback.textContent = `Blocked: ${err.detail || "Invalid request"}`;
    }
  });

  document.getElementById("generate-code-btn").addEventListener("click", async () => {
    const feedback = document.getElementById("generate-feedback");
    if (!activeProject) {
      feedback.textContent = "Complete Step 1 intake first.";
      return;
    }
    feedback.textContent = "Synthesizing 6 modules...";
    const model = document.getElementById("model-select").value;
    const resp = await fetch(`/api/projects/${activeProject.project_id}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model, prefer_live_gemini: true }),
    });
    if (resp.ok) {
      activeProject = await resp.json();
      feedback.textContent = `Generated 6 modules via ${activeProject.model_used}`;
      renderActiveProject();
      await refreshProjects();
      setActiveStep(3);
    } else {
      feedback.textContent = "Code generation failed.";
    }
  });

  document.getElementById("run-sandbox-btn").addEventListener("click", async () => {
    const feedback = document.getElementById("sandbox-trigger-feedback");
    if (!activeProject || !activeProject.modules?.length) {
      feedback.textContent = "Generate the 6 modules in Step 2 first.";
      return;
    }
    feedback.textContent = "Running AST policy gate & Sandbox dry-run...";
    const resp = await fetch(`/api/projects/${activeProject.project_id}/sandbox-run`, {
      method: "POST",
    });
    if (resp.ok) {
      activeProject = await resp.json();
      feedback.textContent = `Sandbox ${activeProject.sandbox_result.status} (${activeProject.sandbox_result.records_fetched} users)`;
      renderActiveProject();
      await refreshProjects();
      setActiveStep(4);
    } else {
      feedback.textContent = "Sandbox execution failed.";
    }
  });

  document.getElementById("promote-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const feedback = document.getElementById("promote-feedback");
    if (!activeProject) {
      feedback.textContent = "Select or create a project first.";
      return;
    }
    const approved_by = document.getElementById("approver-input").value;
    const resp = await fetch(`/api/projects/${activeProject.project_id}/promote`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved_by }),
    });
    if (resp.ok) {
      activeProject = await resp.json();
      feedback.textContent = `Promoted to Production (approved by ${activeProject.prod_approved_by})`;
      renderActiveProject();
      await refreshProjects();
      updateHeaderBadge(5);
    } else {
      const err = await resp.json();
      feedback.textContent = err.detail || "Promotion blocked.";
    }
  });

  refreshHealth();
  refreshProjects();
});
