const state = {
  memoryLibraryRecords: [],
  activeMemoryRecordId: null,
  sourceFilter: "all",
  timeFilter: "all",
  groupMode: "source",
  sortOrder: "newest",
};

const elements = {
  apiStatus: document.querySelector("#apiStatus"),
  toast: document.querySelector("#toast"),
  memoryRecordList: document.querySelector("#memoryRecordList"),
  memoryEditorForm: document.querySelector("#memoryEditorForm"),
  memoryEditorEmpty: document.querySelector("#memoryEditorEmpty"),
  memoryEditorId: document.querySelector("#memoryEditorId"),
  memoryEditorTitle: document.querySelector("#memoryEditorTitle"),
  memoryEditorSummary: document.querySelector("#memoryEditorSummary"),
  memoryEditorText: document.querySelector("#memoryEditorText"),
  memoryEditorTags: document.querySelector("#memoryEditorTags"),
  refreshMemoryLibraryButton: document.querySelector("#refreshMemoryLibraryButton"),
  deleteMemoryRecordButton: document.querySelector("#deleteMemoryRecordButton"),
  memorySourceFilter: document.querySelector("#memorySourceFilter"),
  memoryTimeFilter: document.querySelector("#memoryTimeFilter"),
  memoryGroupMode: document.querySelector("#memoryGroupMode"),
  memorySortOrder: document.querySelector("#memorySortOrder"),
  memoryRecordCount: document.querySelector("#memoryRecordCount"),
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

function renderMemoryLibrary() {
  renderMemoryControls();
  const records = sortMemoryRecords(filterMemoryRecords(state.memoryLibraryRecords));
  elements.memoryRecordCount.textContent = `${records.length} / ${state.memoryLibraryRecords.length} records`;
  if (records.length === 0) {
    elements.memoryRecordList.innerHTML = '<div class="snapshot-empty">No memory records yet</div>';
    clearMemoryEditor();
    return;
  }
  if (!records.some((record) => record.memory_id === state.activeMemoryRecordId)) {
    state.activeMemoryRecordId = records[0].memory_id;
  }
  const activeRecord = records.find((record) => record.memory_id === state.activeMemoryRecordId);
  if (activeRecord) {
    populateMemoryEditor(activeRecord);
  }
  elements.memoryRecordList.innerHTML = renderMemoryRecordGroups(records);
  elements.memoryRecordList.querySelectorAll("button[data-memory-id]").forEach((button) => {
    button.addEventListener("click", () => {
      const memoryId = button.dataset.memoryId;
      const record = records.find((item) => item.memory_id === memoryId);
      if (record) {
        state.activeMemoryRecordId = memoryId;
        populateMemoryEditor(record);
        renderMemoryLibrary();
      }
    });
  });
}

function renderMemoryControls() {
  syncFilterState();
  const sourceCounts = new Map();
  state.memoryLibraryRecords.forEach((record) => {
    sourceCounts.set(record.source_id, (sourceCounts.get(record.source_id) || 0) + 1);
  });
  if (state.sourceFilter !== "all" && !sourceCounts.has(state.sourceFilter)) {
    state.sourceFilter = "all";
  }
  elements.memorySourceFilter.innerHTML = [
    '<option value="all">All sources</option>',
    ...Array.from(sourceCounts.entries())
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([source, count]) => `<option value="${escapeHtml(source)}">${escapeHtml(source)} (${count})</option>`),
  ].join("");
  elements.memorySourceFilter.value = state.sourceFilter;
  elements.memoryTimeFilter.value = state.timeFilter;
  elements.memoryGroupMode.value = state.groupMode;
  elements.memorySortOrder.value = state.sortOrder;
}

function syncFilterState() {
  state.sourceFilter = elements.memorySourceFilter.value || state.sourceFilter;
  state.timeFilter = elements.memoryTimeFilter.value || state.timeFilter;
  state.groupMode = elements.memoryGroupMode.value || state.groupMode;
  state.sortOrder = elements.memorySortOrder.value || state.sortOrder;
}

function filterMemoryRecords(records) {
  return records.filter((record) => {
    const sourceMatches = state.sourceFilter === "all" || record.source_id === state.sourceFilter;
    return sourceMatches && isRecordInTimeFilter(record);
  });
}

function sortMemoryRecords(records) {
  const direction = state.sortOrder === "oldest" ? 1 : -1;
  return [...records].sort((left, right) => {
    const leftTime = recordTimestamp(left).getTime();
    const rightTime = recordTimestamp(right).getTime();
    if (leftTime === rightTime) {
      return left.title.localeCompare(right.title) * direction;
    }
    return (leftTime - rightTime) * direction;
  });
}

function renderMemoryRecordGroups(records) {
  if (state.groupMode === "none") {
    return records.map((record) => renderMemoryRecordRow(record)).join("");
  }
  const groups = new Map();
  records.forEach((record) => {
    const key = state.groupMode === "time" ? timeBucket(record) : record.source_id;
    if (!groups.has(key)) {
      groups.set(key, []);
    }
    groups.get(key).push(record);
  });
  return Array.from(groups.entries())
    .map(
      ([group, groupedRecords]) => `
        <section class="memory-record-group" aria-label="${escapeHtml(group)}">
          <div class="memory-group-heading">
            <strong>${escapeHtml(group)}</strong>
            <span>${groupedRecords.length}</span>
          </div>
          ${groupedRecords.map((record) => renderMemoryRecordRow(record)).join("")}
        </section>
      `,
    )
    .join("");
}

function renderMemoryRecordRow(record) {
  const active = record.memory_id === state.activeMemoryRecordId ? " active" : "";
  return `
    <button class="memory-record-row${active}" type="button" data-memory-id="${escapeHtml(record.memory_id)}">
      <strong>${escapeHtml(record.title)}</strong>
      <span>${escapeHtml(record.source_id)} · ${escapeHtml(formatDate(recordTimestamp(record)))}</span>
      <small>${escapeHtml(record.summary)}</small>
    </button>
  `;
}

function isRecordInTimeFilter(record) {
  if (state.timeFilter === "all") {
    return true;
  }
  const ageDays = (Date.now() - recordTimestamp(record).getTime()) / 86400000;
  if (state.timeFilter === "today") {
    return ageDays < 1;
  }
  if (state.timeFilter === "week") {
    return ageDays < 7;
  }
  if (state.timeFilter === "month") {
    return ageDays < 30;
  }
  return ageDays >= 30;
}

function timeBucket(record) {
  const ageDays = (Date.now() - recordTimestamp(record).getTime()) / 86400000;
  if (ageDays < 1) {
    return "Today";
  }
  if (ageDays < 7) {
    return "Last 7 days";
  }
  if (ageDays < 30) {
    return "Last 30 days";
  }
  return recordTimestamp(record).getFullYear().toString();
}

function recordTimestamp(record) {
  const rawTimestamp = record.updated_at || record.collected_at || record.created_at || "";
  const parsed = new Date(rawTimestamp);
  return Number.isNaN(parsed.getTime()) ? new Date(0) : parsed;
}

function formatDate(date) {
  if (date.getTime() === 0) {
    return "Unknown time";
  }
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function populateMemoryEditor(record) {
  hideToast();
  elements.memoryEditorEmpty.hidden = true;
  elements.memoryEditorId.value = record.memory_id;
  elements.memoryEditorTitle.value = record.title || "";
  elements.memoryEditorSummary.value = record.summary || "";
  elements.memoryEditorText.value = record.text || "";
  elements.memoryEditorTags.value = (record.tags || []).join(", ");
}

function clearMemoryEditor() {
  state.activeMemoryRecordId = null;
  elements.memoryEditorEmpty.hidden = false;
  elements.memoryEditorId.value = "";
  elements.memoryEditorTitle.value = "";
  elements.memoryEditorSummary.value = "";
  elements.memoryEditorText.value = "";
  elements.memoryEditorTags.value = "";
}

async function loadMemoryRecords() {
  const data = await api("/api/memory-library/records");
  state.memoryLibraryRecords = data.records;
  if (!state.memoryLibraryRecords.some((record) => record.memory_id === state.activeMemoryRecordId)) {
    state.activeMemoryRecordId = null;
  }
  renderMemoryLibrary();
}

async function refreshMemoryLibrary() {
  await loadMemoryRecords();
  showToast("Memory library refreshed");
}

async function saveMemoryRecord(event) {
  event.preventDefault();
  const memoryId = elements.memoryEditorId.value;
  if (!memoryId) {
    showToast("Select a memory record first");
    return;
  }
  await api(`/api/memory-library/records/${encodeURIComponent(memoryId)}`, {
    method: "PATCH",
    body: JSON.stringify({
      title: elements.memoryEditorTitle.value,
      summary: elements.memoryEditorSummary.value,
      text: elements.memoryEditorText.value,
      tags: elements.memoryEditorTags.value,
    }),
  });
  await loadMemoryRecords();
  showToast("Memory record saved");
}

async function deleteMemoryRecord() {
  const memoryId = elements.memoryEditorId.value;
  if (!memoryId) {
    showToast("Select a memory record first");
    return;
  }
  await api(`/api/memory-library/records/${encodeURIComponent(memoryId)}`, {
    method: "DELETE",
  });
  await loadMemoryRecords();
  showToast("Memory record deleted");
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("visible");
  window.clearTimeout(showToast.timeoutId);
  showToast.timeoutId = window.setTimeout(() => {
    hideToast();
  }, 1800);
}

function hideToast() {
  elements.toast.classList.remove("visible");
  elements.toast.textContent = "";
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
    await loadMemoryRecords();
  } catch (error) {
    elements.apiStatus.textContent = "Offline";
    elements.apiStatus.classList.add("error");
    showToast(error.message);
  }
}

elements.refreshMemoryLibraryButton.addEventListener("click", () => refreshMemoryLibrary().catch((error) => showToast(error.message)));
elements.memoryEditorForm.addEventListener("submit", (event) => saveMemoryRecord(event).catch((error) => showToast(error.message)));
elements.deleteMemoryRecordButton.addEventListener("click", () => deleteMemoryRecord().catch((error) => showToast(error.message)));
[elements.memorySourceFilter, elements.memoryTimeFilter, elements.memoryGroupMode, elements.memorySortOrder].forEach((element) => {
  element.addEventListener("change", () => {
    syncFilterState();
    renderMemoryLibrary();
  });
});

window.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
  boot();
});
