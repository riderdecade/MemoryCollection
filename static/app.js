const state = {
  providers: [],
  questionPacks: [],
  snapshots: [],
  selectedSnapshotIds: new Set(),
  onboardingChecklist: null,
  activeAutomationJobId: null,
  progressPollId: null,
};

const elements = {
  apiStatus: document.querySelector("#apiStatus"),
  sourceProvider: document.querySelector("#sourceProvider"),
  automationProvider: document.querySelector("#automationProvider"),
  targetProvider: document.querySelector("#targetProvider"),
  migrationTargets: document.querySelector("#migrationTargets"),
  memoryQuestion: document.querySelector("#memoryQuestion"),
  rawText: document.querySelector("#rawText"),
  tags: document.querySelector("#tags"),
  captureForm: document.querySelector("#captureForm"),
  transferForm: document.querySelector("#transferForm"),
  snapshotList: document.querySelector("#snapshotList"),
  promptOutput: document.querySelector("#promptOutput"),
  toast: document.querySelector("#toast"),
  refreshButton: document.querySelector("#refreshButton"),
  copyQuestionButton: document.querySelector("#copyQuestionButton"),
  copyPromptButton: document.querySelector("#copyPromptButton"),
  copyMigrationCommandButton: document.querySelector("#copyMigrationCommandButton"),
  copyAgentTaskButton: document.querySelector("#copyAgentTaskButton"),
  createOnboardingButton: document.querySelector("#createOnboardingButton"),
  createAgentTaskButton: document.querySelector("#createAgentTaskButton"),
  runAutomationButton: document.querySelector("#runAutomationButton"),
  migrationStatus: document.querySelector("#migrationStatus"),
  migrationProgress: document.querySelector("#migrationProgress"),
  migrationProgressLabel: document.querySelector("#migrationProgressLabel"),
  migrationProgressPercent: document.querySelector("#migrationProgressPercent"),
  migrationProgressFill: document.querySelector("#migrationProgressFill"),
  migrationProgressMeta: document.querySelector("#migrationProgressMeta"),
  onboardingPanel: document.querySelector("#onboardingPanel"),
  onboardingSteps: document.querySelector("#onboardingSteps"),
  migrationCommandOutput: document.querySelector("#migrationCommandOutput"),
  agentTaskOutput: document.querySelector("#agentTaskOutput"),
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail || `Request failed: ${response.status}`);
  }
  return response.json();
}

function providerName(providerId) {
  return state.providers.find((provider) => provider.id === providerId)?.name || providerId;
}

function renderProviders() {
  const options = state.providers
    .map((provider) => `<option value="${provider.id}">${provider.name}</option>`)
    .join("");
  elements.sourceProvider.innerHTML = options;
  elements.automationProvider.innerHTML = options;
  elements.targetProvider.innerHTML = options;
  elements.targetProvider.value = "gemini";
  updateMemoryQuestion();
  renderMigrationTargets();
}

function updateMemoryQuestion() {
  const provider = state.providers.find((item) => item.id === elements.sourceProvider.value);
  elements.memoryQuestion.value = provider?.memory_question || "";
}

function renderMigrationTargets() {
  const sourceProviderId = elements.automationProvider.value;
  const targetProviders = state.providers.filter(
    (provider) => provider.supports_web_automation && provider.id !== sourceProviderId
  );
  elements.migrationTargets.innerHTML = targetProviders
    .map((provider) => {
      const checked = ["chatgpt", "gemini", "deepseek"].includes(provider.id) ? "checked" : "";
      return `
        <label class="target-option">
          <input type="checkbox" value="${provider.id}" ${checked} />
          <span>${escapeHtml(provider.name)}</span>
          <span class="status-chip status-${escapeHtml(provider.automation_status || "manual")}">${escapeHtml(provider.automation_status || "manual")}</span>
        </label>
      `;
    })
    .join("");
  state.onboardingChecklist = null;
  renderOnboardingChecklist();
}

function selectedMigrationTargets() {
  return Array.from(elements.migrationTargets.querySelectorAll("input:checked")).map((input) => input.value);
}

function renderOnboardingChecklist() {
  const checklist = state.onboardingChecklist;
  if (!checklist) {
    elements.onboardingPanel.hidden = true;
    elements.migrationCommandOutput.textContent = "";
    elements.onboardingSteps.innerHTML = "";
    return;
  }
  elements.onboardingPanel.hidden = false;
  elements.migrationCommandOutput.textContent = checklist.migration_command;
  elements.onboardingSteps.innerHTML = checklist.steps
    .map((step, index) => {
      const command = step.command ? `<code>${escapeHtml(step.command)}</code>` : "";
      const status = step.automation_status ? `<span class="status-chip status-${escapeHtml(step.automation_status)}">${escapeHtml(step.automation_status)}</span>` : "";
      return `
        <article class="onboarding-step">
          <div class="step-index">${index + 1}</div>
          <div>
            <div class="step-title">
              <strong>${escapeHtml(step.title)}</strong>
              ${status}
            </div>
            <p>${escapeHtml(step.detail)}</p>
            ${command}
          </div>
        </article>
      `;
    })
    .join("");
}

function renderMigrationProgress(progress) {
  const safeProgress = progress || { percent: 0, label: "Queued", completed: 0, total: 0, stage: "queued" };
  const percentSource = progress ? progress.percent : safeProgress.percent;
  const percent = Math.max(0, Math.min(100, Number(percentSource) || 0));
  elements.migrationProgressLabel.textContent = safeProgress.label || safeProgress.stage || "Queued";
  elements.migrationProgressPercent.textContent = `${percent}%`;
  elements.migrationProgressFill.style.width = `${percent}%`;
  elements.migrationProgressMeta.textContent = `${safeProgress.completed || 0} of ${safeProgress.total || 0} steps`;
  const track = elements.migrationProgress.querySelector(".progress-track");
  track.setAttribute("aria-valuenow", String(percent));
  elements.migrationProgress.dataset.stage = safeProgress.stage || "queued";
}

function renderSnapshots() {
  if (state.snapshots.length === 0) {
    elements.snapshotList.innerHTML = `<div class="snapshot-empty">No snapshots yet</div>`;
    return;
  }

  elements.snapshotList.innerHTML = state.snapshots
    .map((snapshot) => {
      const checked = state.selectedSnapshotIds.has(snapshot.id) ? "checked" : "";
      const tags = snapshot.tags
        .map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`)
        .join("");
      return `
        <article class="snapshot-card">
          <input type="checkbox" data-snapshot-id="${snapshot.id}" ${checked} aria-label="Select ${escapeHtml(snapshot.title)}" />
          <div>
            <div class="snapshot-title">
              <strong>${escapeHtml(snapshot.title)}</strong>
              <span class="provider-chip">${escapeHtml(providerName(snapshot.source_provider))}</span>
            </div>
            <p class="snapshot-summary">${escapeHtml(snapshot.summary)}</p>
            <div class="snapshot-meta">
              ${tags}
              <span class="tag-chip">${formatDate(snapshot.created_at)}</span>
            </div>
          </div>
        </article>
      `;
    })
    .join("");

  elements.snapshotList.querySelectorAll("input[type='checkbox']").forEach((checkbox) => {
    checkbox.addEventListener("change", () => {
      const snapshotId = checkbox.dataset.snapshotId;
      if (checkbox.checked) {
        state.selectedSnapshotIds.add(snapshotId);
      } else {
        state.selectedSnapshotIds.delete(snapshotId);
      }
    });
  });
}

async function loadProviders() {
  const data = await api("/api/providers");
  state.providers = data.providers;
  renderProviders();
}

async function loadQuestionPacks() {
  const data = await api("/api/question-packs");
  state.questionPacks = data.question_packs;
}

async function loadSnapshots() {
  const data = await api("/api/snapshots");
  state.snapshots = data.snapshots;
  const knownIds = new Set(state.snapshots.map((snapshot) => snapshot.id));
  state.selectedSnapshotIds.forEach((snapshotId) => {
    if (!knownIds.has(snapshotId)) {
      state.selectedSnapshotIds.delete(snapshotId);
    }
  });
  renderSnapshots();
}

async function saveCapture(event) {
  event.preventDefault();
  const tags = elements.tags.value
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
  const data = await api("/api/captures", {
    method: "POST",
    body: JSON.stringify({
      source_provider: elements.sourceProvider.value,
      raw_text: elements.rawText.value,
      tags,
      source_question: elements.memoryQuestion.value,
    }),
  });
  state.selectedSnapshotIds.add(data.snapshot.id);
  elements.rawText.value = "";
  elements.tags.value = "";
  await loadSnapshots();
  showToast("Snapshot saved");
}

async function generateTransfer(event) {
  event.preventDefault();
  const snapshotIds = Array.from(state.selectedSnapshotIds);
  if (snapshotIds.length === 0) {
    showToast("Select at least one snapshot");
    return;
  }
  const data = await api("/api/transfer", {
    method: "POST",
    body: JSON.stringify({
      target_provider: elements.targetProvider.value,
      snapshot_ids: snapshotIds,
    }),
  });
  elements.promptOutput.value = data.prompt;
  showToast("Prompt generated");
}

async function createAgentTask() {
  const sourceProviderId = elements.automationProvider.value;
  const targetProviderIds = selectedMigrationTargets();
  if (targetProviderIds.length === 0) {
    showToast("Select at least one target");
    return;
  }
  elements.migrationStatus.textContent = `Preparing ${providerName(sourceProviderId)} to ${targetProviderIds.map(providerName).join(", ")}`;
  const data = await api("/api/agent/tasks", {
    method: "POST",
    body: JSON.stringify({
      source_provider: sourceProviderId,
      target_providers: targetProviderIds,
      question_pack_id: "full_memory",
    }),
  });
  elements.agentTaskOutput.value = data.task_prompt;
  elements.migrationStatus.textContent = "Agent task ready";
  showToast("Agent steps created");
}

async function createOnboardingChecklist() {
  const sourceProviderId = elements.automationProvider.value;
  const targetProviderIds = selectedMigrationTargets();
  if (targetProviderIds.length === 0) {
    showToast("Select at least one target");
    return;
  }
  elements.migrationStatus.textContent = `Preparing ${providerName(sourceProviderId)} onboarding`;
  const data = await api("/api/onboarding/checklist", {
    method: "POST",
    body: JSON.stringify({
      source_provider: sourceProviderId,
      target_providers: targetProviderIds,
      endpoint: "http://127.0.0.1:9222",
    }),
  });
  state.onboardingChecklist = data;
  renderOnboardingChecklist();
  elements.migrationStatus.textContent = "Onboarding checklist ready";
  showToast("Checklist ready");
}

async function runAutomationCapture() {
  const providerId = elements.automationProvider.value;
  renderMigrationProgress({ percent: 1, stage: "running", label: `Starting ${providerName(providerId)} capture`, completed: 0, total: 0 });
  elements.migrationStatus.textContent = `Running ${providerName(providerId)} capture`;
  const data = await api("/api/automation/jobs", {
    method: "POST",
    body: JSON.stringify({
      provider_id: providerId,
      question_pack_id: "full_memory",
    }),
  });
  state.activeAutomationJobId = data.job.id;
  renderMigrationProgress(data.job.progress);
  pollAutomationJob(data.job.id);
}

async function pollAutomationJob(jobId) {
  window.clearTimeout(state.progressPollId);
  const data = await api(`/api/automation/jobs/${jobId}`);
  renderMigrationProgress(data.job.progress);
  elements.migrationStatus.textContent = data.job.progress.label;
  if (["completed", "failed", "waiting_for_login"].includes(data.job.status)) {
    if (data.job.snapshot_id) {
      state.selectedSnapshotIds.add(data.job.snapshot_id);
      await loadSnapshots();
    }
    showToast(data.job.status === "completed" ? "Capture completed" : data.job.progress.label);
    return;
  }
  state.progressPollId = window.setTimeout(() => pollAutomationJob(jobId).catch((error) => showToast(error.message)), 1000);
}

async function copyText(text, message) {
  if (!text.trim()) {
    showToast("Nothing to copy");
    return;
  }
  await navigator.clipboard.writeText(text);
  showToast(message);
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("visible");
  window.clearTimeout(showToast.timeoutId);
  showToast.timeoutId = window.setTimeout(() => {
    elements.toast.classList.remove("visible");
  }, 1800);
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function boot() {
  try {
    await api("/api/health");
    elements.apiStatus.textContent = "Ready";
    elements.apiStatus.classList.add("ready");
    await loadProviders();
    await loadQuestionPacks();
    await loadSnapshots();
    renderMigrationProgress();
  } catch (error) {
    elements.apiStatus.textContent = "Offline";
    elements.apiStatus.classList.add("error");
    showToast(error.message);
  }
}

elements.sourceProvider.addEventListener("change", updateMemoryQuestion);
elements.automationProvider.addEventListener("change", renderMigrationTargets);
elements.migrationTargets.addEventListener("change", () => {
  state.onboardingChecklist = null;
  renderOnboardingChecklist();
});
elements.captureForm.addEventListener("submit", (event) => saveCapture(event).catch((error) => showToast(error.message)));
elements.transferForm.addEventListener("submit", (event) => generateTransfer(event).catch((error) => showToast(error.message)));
elements.refreshButton.addEventListener("click", () => loadSnapshots().catch((error) => showToast(error.message)));
elements.copyQuestionButton.addEventListener("click", () => copyText(elements.memoryQuestion.value, "Question copied"));
elements.copyPromptButton.addEventListener("click", () => copyText(elements.promptOutput.value, "Prompt copied"));
elements.copyMigrationCommandButton.addEventListener("click", () => copyText(elements.migrationCommandOutput.textContent, "Command copied"));
elements.copyAgentTaskButton.addEventListener("click", () => copyText(elements.agentTaskOutput.value, "Agent task copied"));
elements.createOnboardingButton.addEventListener("click", () => createOnboardingChecklist().catch((error) => showToast(error.message)));
elements.createAgentTaskButton.addEventListener("click", () => createAgentTask().catch((error) => showToast(error.message)));
elements.runAutomationButton.addEventListener("click", () => runAutomationCapture().catch((error) => showToast(error.message)));

window.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
  boot();
});