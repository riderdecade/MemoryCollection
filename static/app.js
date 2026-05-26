const state = {
  memoryRecords: [],
  memorySources: [],
  activeMemoryId: null,
};

const elements = {
  apiStatus: document.querySelector("#apiStatus"),
  memorySourceFilter: document.querySelector("#memorySourceFilter"),
  memoryStoreFilter: document.querySelector("#memoryStoreFilter"),
  memorySortOrder: document.querySelector("#memorySortOrder"),
  memoryRecordList: document.querySelector("#memoryRecordList"),
  memoryEditorForm: document.querySelector("#memoryEditorForm"),
  memoryEditorEmpty: document.querySelector("#memoryEditorEmpty"),
  memoryEditorFields: document.querySelector("#memoryEditorFields"),
  memoryEditorMeta: document.querySelector("#memoryEditorMeta"),
  memoryTitleInput: document.querySelector("#memoryTitleInput"),
  memoryTagsInput: document.querySelector("#memoryTagsInput"),
  memorySummaryInput: document.querySelector("#memorySummaryInput"),
  memoryTextInput: document.querySelector("#memoryTextInput"),
  deleteMemoryButton: document.querySelector("#deleteMemoryButton"),
  refreshMemoryButton: document.querySelector("#refreshMemoryButton"),
  toast: document.querySelector("#toast"),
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

function renderMemorySources() {
  const current = elements.memorySourceFilter.value;
  const options = [`<option value="">All sources</option>`]
    .concat(
      state.memorySources.map((source) => {
        const label = `${source.source_id} · ${source.source_type} · ${source.store} (${source.count})`;
        return `<option value="${escapeHtml(source.source_id)}">${escapeHtml(label)}</option>`;
      })
    )
    .join("");
  elements.memorySourceFilter.innerHTML = options;
  if (Array.from(elements.memorySourceFilter.options).some((option) => option.value === current)) {
    elements.memorySourceFilter.value = current;
  }
}

function renderMemoryRecords() {
  const records = sortedMemoryRecords();
  if (records.length === 0) {
    elements.memoryRecordList.innerHTML = `<div class="empty-state">No memory records</div>`;
    state.activeMemoryId = null;
    renderMemoryEditor();
    return;
  }

  if (!records.some((record) => record.memory_id === state.activeMemoryId)) {
    state.activeMemoryId = records[0].memory_id;
  }

  elements.memoryRecordList.innerHTML = records
    .map((record) => {
      const active = record.memory_id === state.activeMemoryId ? "active" : "";
      const tags = (record.tags || []).map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`).join("");
      return `
        <button class="memory-record-row ${active}" type="button" data-memory-id="${escapeHtml(record.memory_id)}">
          <span class="memory-row-title">${escapeHtml(record.title || "Untitled")}</span>
          <span class="memory-row-summary">${escapeHtml(record.summary || record.text || "")}</span>
          <span class="memory-row-meta">
            <span class="provider-chip">${escapeHtml(record.source_id)}</span>
            <span class="tag-chip">${escapeHtml(record.store)}</span>
            <span class="tag-chip">${formatDate(record.updated_at || record.created_at)}</span>
            ${tags}
          </span>
        </button>
      `;
    })
    .join("");

  elements.memoryRecordList.querySelectorAll(".memory-record-row").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeMemoryId = button.dataset.memoryId;
      renderMemoryRecords();
    });
  });
  renderMemoryEditor();
}

function sortedMemoryRecords() {
  const records = [...state.memoryRecords];
  const direction = elements.memorySortOrder.value === "updated_asc" ? 1 : -1;
  return records.sort((left, right) => {
    const leftTime = new Date(left.updated_at || left.collected_at || left.created_at).getTime() || 0;
    const rightTime = new Date(right.updated_at || right.collected_at || right.created_at).getTime() || 0;
    return (leftTime - rightTime) * direction;
  });
}

function renderMemoryEditor() {
  const record = state.memoryRecords.find((item) => item.memory_id === state.activeMemoryId);
  if (!record) {
    elements.memoryEditorEmpty.hidden = false;
    elements.memoryEditorFields.hidden = true;
    return;
  }

  elements.memoryEditorEmpty.hidden = true;
  elements.memoryEditorFields.hidden = false;
  elements.memoryEditorMeta.innerHTML = `
    <span class="provider-chip">${escapeHtml(record.source_id)}</span>
    <span class="tag-chip">${escapeHtml(record.source_type)}</span>
    <span class="tag-chip">${escapeHtml(record.store)}</span>
    <span class="tag-chip">${escapeHtml(formatDate(record.updated_at || record.created_at))}</span>
  `;
  elements.memoryTitleInput.value = record.title || "";
  elements.memoryTagsInput.value = (record.tags || []).join(", ");
  elements.memorySummaryInput.value = record.summary || "";
  elements.memoryTextInput.value = record.text || "";
}

async function loadMemorySources() {
  const data = await api("/api/memory-library/sources");
  state.memorySources = data.sources;
  renderMemorySources();
}

async function loadMemoryRecords() {
  const params = new URLSearchParams();
  if (elements.memorySourceFilter.value) {
    params.set("source_id", elements.memorySourceFilter.value);
  }
  if (elements.memoryStoreFilter.value) {
    params.set("store", elements.memoryStoreFilter.value);
  }
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const data = await api(`/api/memory-library/records${suffix}`);
  state.memoryRecords = data.records;
  renderMemoryRecords();
}

async function refreshMemoryLibrary() {
  await loadMemorySources();
  await loadMemoryRecords();
}

async function saveMemoryRecord(event) {
  event.preventDefault();
  const record = state.memoryRecords.find((item) => item.memory_id === state.activeMemoryId);
  if (!record) {
    showToast("Select a memory record");
    return;
  }

  const tags = elements.memoryTagsInput.value
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
  const data = await api(`/api/memory-library/records/${encodeURIComponent(record.memory_id)}`, {
    method: "PATCH",
    body: JSON.stringify({
      title: elements.memoryTitleInput.value,
      text: elements.memoryTextInput.value,
      summary: elements.memorySummaryInput.value,
      tags,
    }),
  });

  const index = state.memoryRecords.findIndex((item) => item.memory_id === data.record.memory_id);
  if (index >= 0) {
    state.memoryRecords[index] = data.record;
  }
  state.activeMemoryId = data.record.memory_id;
  renderMemoryRecords();
  showToast("Memory saved");
}

async function deleteMemoryRecord() {
  const record = state.memoryRecords.find((item) => item.memory_id === state.activeMemoryId);
  if (!record) {
    showToast("Select a memory record");
    return;
  }
  const confirmed = window.confirm(`Delete memory \"${record.title || record.memory_id}\"? This cannot be undone.`);
  if (!confirmed) {
    return;
  }

  await api(`/api/memory-library/records/${encodeURIComponent(record.memory_id)}`, {
    method: "DELETE",
  });

  state.memoryRecords = state.memoryRecords.filter((item) => item.memory_id !== record.memory_id);
  const nextRecord = sortedMemoryRecords()[0];
  state.activeMemoryId = nextRecord ? nextRecord.memory_id : null;
  renderMemoryRecords();
  await loadMemorySources();
  showToast("Memory deleted");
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
    await refreshMemoryLibrary();
  } catch (error) {
    elements.apiStatus.textContent = "Offline";
    elements.apiStatus.classList.add("error");
    showToast(error.message);
  }
}

elements.refreshMemoryButton.addEventListener("click", () => refreshMemoryLibrary().catch((error) => showToast(error.message)));
elements.memorySourceFilter.addEventListener("change", () => loadMemoryRecords().catch((error) => showToast(error.message)));
elements.memoryStoreFilter.addEventListener("change", () => loadMemoryRecords().catch((error) => showToast(error.message)));
elements.memorySortOrder.addEventListener("change", renderMemoryRecords);
elements.memoryEditorForm.addEventListener("submit", (event) => saveMemoryRecord(event).catch((error) => showToast(error.message)));
elements.deleteMemoryButton.addEventListener("click", () => deleteMemoryRecord().catch((error) => showToast(error.message)));

window.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
  boot();
});