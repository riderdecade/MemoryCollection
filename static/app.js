const state = {
  memoryLibraryRecords: [],
  activeMemoryRecordId: null,
  sourceFilter: "all",
  timeFilter: "all",
  groupMode: "source",
  sortOrder: "newest",
  searchQuery: "",
  editorDirty: false,
  mobileMode: "browse",
  editorMode: "edit",
};

const elements = {
  apiStatus: document.querySelector("#apiStatus"),
  toast: document.querySelector("#toast"),
  memoryWorkbench: document.querySelector("#memoryWorkbench"),
  memoryMobileModeToggle: document.querySelector("#memoryMobileModeToggle"),
  mobileModeButtons: document.querySelectorAll("[data-mobile-mode]"),
  editorModeToggle: document.querySelector("#editorModeToggle"),
  editorModeButtons: document.querySelectorAll("[data-editor-mode]"),
  editorMetaBar: document.querySelector("#editorMetaBar"),
  editorWritePane: document.querySelector("#editorWritePane"),
  editorPreviewPane: document.querySelector("#editorPreviewPane"),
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
  memorySearchInput: document.querySelector("#memorySearchInput"),
  memorySummaryStats: document.querySelector("#memorySummaryStats"),
  sourceAtlas: document.querySelector("#sourceAtlas"),
  selectedMemoryTitle: document.querySelector("#selectedMemoryTitle"),
  selectedMemoryMeta: document.querySelector("#selectedMemoryMeta"),
  saveStateIndicator: document.querySelector("#saveStateIndicator"),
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
  const previousActiveMemoryRecordId = state.activeMemoryRecordId;
  const filteredRecords = sortMemoryRecords(filterMemoryRecords(state.memoryLibraryRecords));
  elements.memoryRecordCount.textContent = `${filteredRecords.length} / ${state.memoryLibraryRecords.length} records`;

  if (filteredRecords.length === 0) {
    elements.memoryRecordList.innerHTML = '<div class="snapshot-empty">No memory records found</div>';
    if (!state.editorDirty) {
      clearMemoryEditor();
    }
    refreshIcons();
    return;
  }

  if (!filteredRecords.some((record) => record.memory_id === state.activeMemoryRecordId) && !state.editorDirty) {
    state.activeMemoryRecordId = filteredRecords[0].memory_id;
  }

  const activeRecord = state.memoryLibraryRecords.find((record) => record.memory_id === state.activeMemoryRecordId);
  if (activeRecord && (!state.editorDirty || previousActiveMemoryRecordId !== activeRecord.memory_id)) {
    populateMemoryEditor(activeRecord);
  }

  elements.memoryRecordList.innerHTML = renderMemoryRecordGroups(filteredRecords);
  elements.memoryRecordList.querySelectorAll("button[data-memory-id]").forEach((button) => {
    button.addEventListener("click", () => {
      const memoryId = button.dataset.memoryId;
      if (!memoryId || memoryId === state.activeMemoryRecordId) {
        return;
      }
      if (!confirmDiscardIfDirty()) {
        return;
      }
      state.activeMemoryRecordId = memoryId;
      state.editorDirty = false;
      renderMemoryLibrary();
      switchMobileMode("edit");
      scrollEditorIntoViewOnNarrowScreens();
    });
  });
  refreshIcons();
}

function renderMemoryControls() {
  const sourceCounts = new Map();
  state.memoryLibraryRecords.forEach((record) => {
    const sourceId = record.source_id || "unknown";
    sourceCounts.set(sourceId, (sourceCounts.get(sourceId) || 0) + 1);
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
  elements.memorySearchInput.value = state.searchQuery;
  renderMemorySummaryStats(sourceCounts);
  renderSourceAtlas(sourceCounts);
}

function syncFilterState() {
  state.sourceFilter = elements.memorySourceFilter.value || state.sourceFilter;
  state.timeFilter = elements.memoryTimeFilter.value || state.timeFilter;
  state.groupMode = elements.memoryGroupMode.value || state.groupMode;
  state.sortOrder = elements.memorySortOrder.value || state.sortOrder;
  state.searchQuery = elements.memorySearchInput.value || "";
}

function renderMemorySummaryStats(sourceCounts) {
  const latestRecord = sortMemoryRecords(state.memoryLibraryRecords)[0];
  const latestDate = latestRecord ? formatCompactDate(recordTimestamp(latestRecord)) : "None";
  elements.memorySummaryStats.innerHTML = `
    <div>
      <span>Records</span>
      <strong>${state.memoryLibraryRecords.length}</strong>
    </div>
    <div>
      <span>Sources</span>
      <strong>${sourceCounts.size}</strong>
    </div>
    <div>
      <span>Latest</span>
      <strong>${escapeHtml(latestDate)}</strong>
    </div>
  `;
}

function renderSourceAtlas(sourceCounts) {
  const sourceButtons = Array.from(sourceCounts.entries())
    .sort(([, leftCount], [, rightCount]) => rightCount - leftCount)
    .map(([source, count]) => {
      const active = state.sourceFilter === source ? " active" : "";
      return `
        <button class="source-atlas-button${active}" type="button" data-source-filter="${escapeHtml(source)}">
          <span>${escapeHtml(source)}</span>
          <strong>${count}</strong>
        </button>
      `;
    })
    .join("");

  elements.sourceAtlas.innerHTML = `
    <button class="source-atlas-button${state.sourceFilter === "all" ? " active" : ""}" type="button" data-source-filter="all">
      <span>All</span>
      <strong>${state.memoryLibraryRecords.length}</strong>
    </button>
    ${sourceButtons}
  `;

  elements.sourceAtlas.querySelectorAll("[data-source-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      state.sourceFilter = button.dataset.sourceFilter || "all";
      renderMemoryLibrary();
    });
  });
}

function filterMemoryRecords(records) {
  return records.filter((record) => {
    const sourceMatches = state.sourceFilter === "all" || (record.source_id || "unknown") === state.sourceFilter;
    return sourceMatches && isRecordInTimeFilter(record) && matchesSearchQuery(record);
  });
}

function matchesSearchQuery(record) {
  const query = state.searchQuery.trim().toLowerCase();
  if (!query) {
    return true;
  }
  const searchable = [
    record.title,
    record.summary,
    record.text,
    record.source_id,
    ...(Array.isArray(record.tags) ? record.tags : []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return searchable.includes(query);
}

function sortMemoryRecords(records) {
  const direction = state.sortOrder === "oldest" ? 1 : -1;
  return [...records].sort((left, right) => {
    const leftTime = recordTimestamp(left).getTime();
    const rightTime = recordTimestamp(right).getTime();
    if (leftTime === rightTime) {
      return recordTitle(left).localeCompare(recordTitle(right)) * direction;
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
    const key = state.groupMode === "time" ? timeBucket(record) : record.source_id || "unknown";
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
  const tags = Array.isArray(record.tags) ? record.tags.slice(0, 3) : [];
  return `
    <button class="memory-record-row${active}" type="button" data-memory-id="${escapeHtml(record.memory_id)}">
      <span class="record-row-topline">
        <strong>${escapeHtml(recordTitle(record))}</strong>
        <span>${escapeHtml(record.source_id || "unknown")}</span>
      </span>
      <span class="record-row-meta">
        <i data-lucide="clock"></i>
        ${escapeHtml(formatDate(recordTimestamp(record)))}
      </span>
      <small>${escapeHtml(record.summary || record.text || "No summary")}</small>
      ${
        tags.length
          ? `<span class="record-tag-row">${tags.map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`).join("")}</span>`
          : ""
      }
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

function formatCompactDate(date) {
  if (date.getTime() === 0) {
    return "None";
  }
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function formatDateTime(date) {
  if (date.getTime() === 0) {
    return "Unknown time";
  }
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function recordTitle(record) {
  return record.title || record.summary || record.source_id || "Untitled memory";
}

function populateMemoryEditor(record) {
  hideToast();
  elements.memoryEditorForm.classList.add("has-record");
  elements.memoryEditorEmpty.hidden = true;
  elements.memoryEditorId.value = record.memory_id;
  elements.memoryEditorTitle.value = record.title || "";
  elements.memoryEditorSummary.value = record.summary || "";
  elements.memoryEditorText.value = record.text || "";
  elements.memoryEditorTags.value = (record.tags || []).join(", ");
  elements.selectedMemoryTitle.textContent = recordTitle(record);
  renderSelectedMemoryMeta(record);
  state.editorDirty = false;
  setSaveState("saved", "Synced");
  renderEditorMetrics();
  renderEditorPreview();
}

function renderSelectedMemoryMeta(record) {
  const tags = Array.isArray(record.tags) ? record.tags : [];
  elements.selectedMemoryMeta.innerHTML = `
    <span><i data-lucide="database"></i>${escapeHtml(record.source_id || "unknown")}</span>
    <span><i data-lucide="clock"></i>${escapeHtml(formatDateTime(recordTimestamp(record)))}</span>
    <span><i data-lucide="file-text"></i>${escapeHtml(shortMemoryId(record.memory_id))}</span>
    <span><i data-lucide="tag"></i>${tags.length} tags</span>
  `;
}

function shortMemoryId(memoryId) {
  const value = String(memoryId || "");
  if (value.length <= 18) {
    return value || "No id";
  }
  return `${value.slice(0, 8)}...${value.slice(-7)}`;
}

function clearMemoryEditor() {
  state.activeMemoryRecordId = null;
  state.editorDirty = false;
  elements.memoryEditorForm.classList.remove("has-record");
  elements.memoryEditorEmpty.hidden = false;
  elements.memoryEditorId.value = "";
  elements.memoryEditorTitle.value = "";
  elements.memoryEditorSummary.value = "";
  elements.memoryEditorText.value = "";
  elements.memoryEditorTags.value = "";
  elements.selectedMemoryTitle.textContent = "No record selected";
  elements.selectedMemoryMeta.innerHTML = "";
  setSaveState("idle", "Idle");
  renderEditorMetrics();
  renderEditorPreview();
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

  setSaveState("saving", "Saving");
  await api(`/api/memory-library/records/${encodeURIComponent(memoryId)}`, {
    method: "PATCH",
    body: JSON.stringify({
      title: elements.memoryEditorTitle.value,
      summary: elements.memoryEditorSummary.value,
      text: elements.memoryEditorText.value,
      tags: elements.memoryEditorTags.value,
    }),
  });
  state.editorDirty = false;
  await loadMemoryRecords();
  setSaveState("saved", "Saved");
  showToast("Memory record saved");
}

async function deleteMemoryRecord() {
  const memoryId = elements.memoryEditorId.value;
  if (!memoryId) {
    showToast("Select a memory record first");
    return;
  }
  if (!window.confirm("Delete this memory record?")) {
    return;
  }
  await api(`/api/memory-library/records/${encodeURIComponent(memoryId)}`, {
    method: "DELETE",
  });
  await loadMemoryRecords();
  showToast("Memory record deleted");
}

function setSaveState(status, message) {
  elements.saveStateIndicator.dataset.state = status;
  elements.saveStateIndicator.textContent = message;
}

function confirmDiscardIfDirty() {
  if (!state.editorDirty) {
    return true;
  }
  return window.confirm("Discard unsaved changes?");
}

function markEditorDirty() {
  if (!elements.memoryEditorId.value || state.editorDirty) {
    return;
  }
  state.editorDirty = true;
  setSaveState("dirty", "Unsaved");
}

function handleEditorInput() {
  markEditorDirty();
  renderEditorMetrics();
  renderEditorPreview();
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

function scrollEditorIntoViewOnNarrowScreens() {
  if (window.matchMedia("(max-width: 820px)").matches) {
    elements.memoryEditorForm.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function switchMobileMode(mode) {
  state.mobileMode = mode === "edit" ? "edit" : "browse";
  elements.memoryWorkbench.dataset.mobileMode = state.mobileMode;
  elements.mobileModeButtons.forEach((button) => {
    const active = button.dataset.mobileMode === state.mobileMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
}

function switchEditorMode(mode) {
  state.editorMode = mode === "preview" ? "preview" : "edit";
  const previewMode = state.editorMode === "preview";
  elements.memoryEditorForm.dataset.editorMode = state.editorMode;
  elements.editorWritePane.hidden = previewMode;
  elements.editorPreviewPane.hidden = !previewMode;
  elements.editorModeButtons.forEach((button) => {
    const active = button.dataset.editorMode === state.editorMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  if (previewMode) {
    renderEditorPreview();
  }
}

function renderEditorMetrics() {
  const draft = editorDraft();
  const tags = parseTagInput(draft.tags);
  elements.editorMetaBar.innerHTML = `
    <span><strong>${draft.text.length}</strong> text chars</span>
    <span><strong>${draft.summary.length}</strong> summary chars</span>
    <span><strong>${tags.length}</strong> tags</span>
  `;
}

function renderEditorPreview() {
  const draft = editorDraft();
  const tags = parseTagInput(draft.tags);
  if (!elements.memoryEditorId.value) {
    elements.editorPreviewPane.innerHTML = '<div class="preview-empty">Select a memory record to preview.</div>';
    return;
  }

  elements.editorPreviewPane.innerHTML = `
    <article class="memory-preview-card">
      <header>
        <p class="eyebrow">Preview</p>
        <h3>${escapeHtml(draft.title || "Untitled memory")}</h3>
        <div class="preview-tag-row">
          ${tags.length ? tags.map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`).join("") : '<span class="tag-chip muted">No tags</span>'}
        </div>
      </header>
      <section>
        <h4>Summary</h4>
        <p>${escapeHtml(draft.summary || "No summary")}</p>
      </section>
      <section>
        <h4>Memory Text</h4>
        <pre>${escapeHtml(draft.text || "No memory text")}</pre>
      </section>
    </article>
  `;
}

function editorDraft() {
  return {
    title: elements.memoryEditorTitle.value,
    summary: elements.memoryEditorSummary.value,
    text: elements.memoryEditorText.value,
    tags: elements.memoryEditorTags.value,
  };
}

function parseTagInput(value) {
  return value
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
}

function handleEditorShortcut(event) {
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "s") {
    return;
  }
  if (!elements.memoryEditorId.value) {
    return;
  }
  event.preventDefault();
  saveMemoryRecord(event).catch((error) => {
    setSaveState("error", "Save failed");
    showToast(error.message);
  });
}

function refreshIcons() {
  if (window.lucide) {
    window.lucide.createIcons();
  }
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
    setSaveState("error", "Offline");
    showToast(error.message);
  }
}

elements.refreshMemoryLibraryButton.addEventListener("click", () => refreshMemoryLibrary().catch((error) => showToast(error.message)));
elements.memoryEditorForm.addEventListener("submit", (event) => saveMemoryRecord(event).catch((error) => {
  setSaveState("error", "Save failed");
  showToast(error.message);
}));
elements.deleteMemoryRecordButton.addEventListener("click", () => deleteMemoryRecord().catch((error) => showToast(error.message)));
[elements.memoryEditorTitle, elements.memoryEditorSummary, elements.memoryEditorText, elements.memoryEditorTags].forEach((element) => {
  element.addEventListener("input", handleEditorInput);
});
elements.mobileModeButtons.forEach((button) => {
  button.addEventListener("click", () => switchMobileMode(button.dataset.mobileMode));
});
elements.editorModeButtons.forEach((button) => {
  button.addEventListener("click", () => switchEditorMode(button.dataset.editorMode));
});
[elements.memorySourceFilter, elements.memoryTimeFilter, elements.memoryGroupMode, elements.memorySortOrder].forEach((element) => {
  element.addEventListener("change", () => {
    syncFilterState();
    renderMemoryLibrary();
  });
});
elements.memorySearchInput.addEventListener("input", () => {
  syncFilterState();
  renderMemoryLibrary();
});

window.addEventListener("DOMContentLoaded", () => {
  switchMobileMode(state.mobileMode);
  switchEditorMode(state.editorMode);
  document.addEventListener("keydown", handleEditorShortcut);
  refreshIcons();
  boot();
});
