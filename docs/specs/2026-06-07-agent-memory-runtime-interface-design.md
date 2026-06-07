# Agent Memory Runtime Interface Design

> Status: design spec  
> Date: 2026-06-07  
> Scope: MemoryCollector + HMS bridge, with first-class support for Codex, Claude Code, OpenClaw, and ChatGPT  
> Primary goal: expose a memory system as an agent-usable runtime, not merely as a vector search service

---

## 1. Executive Summary

The first production-facing design should be a **hybrid Agent Memory Runtime**:

```text
MemoryCollector                 HMS
capture and evidence layer  ->  memory runtime kernel
                                Anchor + EP + CaseEdge + Context Compiler

Runtime surfaces:
  MCP tools       -> Codex, Claude Code, OpenClaw
  CLI             -> repo-mounted agents and local automation
  REST/OpenAPI    -> ChatGPT Actions, apps, mobile systems, services
  Python/TS SDK   -> developers embedding memory in products
```

The central interface is **not** `search(query)`. The central interface is:

```text
compile(query, consumer, scope, budget) -> ContextBundle
```

`compile` returns the minimal, evidence-carrying state an agent needs before taking the next action. Search is a helper. The runtime must also support evidence verification, revocation, handoff, feedback, and skill distillation.

The design follows two conclusions from the 2026 Q2 agent-memory survey:

1. MCP has become the practical integration surface for agent hosts.
2. Local-first systems need a REST/SDK layer as well, because ChatGPT, apps, mobile systems, and future embodied systems cannot depend on MCP alone.

Therefore this spec defines one canonical runtime contract and several adapters over it.

---

## 2. Design Drivers

### 2.1 First Consumers

The first version optimizes for these consumers:

| Consumer | Preferred surface | Needs |
| --- | --- | --- |
| Codex | MCP + CLI | discover tools, compile context, verify evidence, ingest solved-task traces |
| Claude Code / cc | MCP + CLI | same as Codex; easy local install and project-scoped memory |
| OpenClaw | MCP + REST | channel/plugin style integration, tool discovery, explicit permissions |
| ChatGPT | REST/OpenAPI | Actions/custom GPT access to compile, ingest, and evidence endpoints |

Secondary consumers:

| Consumer | Preferred surface | Needs |
| --- | --- | --- |
| Local apps | REST + SDK | user profile, project context, editable memory records |
| Mobile systems | REST + event stream | episodic memory, low-latency recall, local privacy controls |
| World models | REST + batch ingest | state deltas, observations, causal traces |
| Embodied systems | REST + event stream | sensor/action episodes, spatial context, safety constraints |

### 2.2 Non-Goals For V1

- Do not build a new hosted SaaS dependency.
- Do not require Neo4j, Postgres, Elasticsearch, or a separate vector service for local use.
- Do not expose raw private memory by default.
- Do not make every integration implement a large monolithic interface.
- Do not treat RAG top-k snippets as the primary product.

### 2.3 Architectural Principles

1. **One anchor, many projections**  
   Raw evidence is stored once as an immutable anchor. EPs, graph edges, ContextIR, skills, and handoff packages reference anchors instead of copying evidence.

2. **Events in, compiled state out**  
   Ingestion accepts raw events from agents, apps, tools, files, browser sessions, and sensors. Query-time output is a compiled state bundle with evidence and obligations.

3. **Local-first, protocol-first**  
   The kernel runs locally by default. Surfaces are protocol adapters over the same core runtime.

4. **Agent-first ergonomics**  
   Agents must be able to discover capabilities, call tools safely, and understand error states without reading source code.

5. **Audit and revocation are first-class**  
   Every compiled fact should be traceable to evidence. Memory can be revoked or superseded without destroying the audit trail.

---

## 3. System Boundary

### 3.1 Responsibilities

```text
MemoryCollector
  - collect memory-like records from web LLMs
  - collect context from apps such as GitHub, Notion, Gmail, Slack
  - preserve raw captures and local audit artifacts
  - normalize records into a local Memory Library
  - push events or records into the Memory Runtime

HMS Runtime Kernel
  - create Anchors from raw evidence
  - create Experience Packets from events
  - build typed CaseEdges
  - promote EPs through Fractal Tower
  - compile ContextIR / prompt blocks under token budgets
  - verify, revoke, reconstruct, handoff, distill

Runtime Adapters
  - MCP server for agent hosts
  - REST/OpenAPI for ChatGPT and apps
  - CLI for mounted coding agents
  - SDKs for direct product integration
```

### 3.2 Deployment Topology

V1 should support one local process that exposes REST and MCP:

```text
┌───────────────────────────────────────────────────────────┐
│ Local Machine                                              │
│                                                           │
│  MemoryCollector CLI/API                                  │
│      │                                                    │
│      │ push MemoryEvent / IntegrationRecord               │
│      ▼                                                    │
│  Agent Memory Runtime                                     │
│      ├── REST/OpenAPI : http://127.0.0.1:9777/v1          │
│      ├── MCP tools    : stdio or local HTTP bridge        │
│      ├── CLI          : memory-runtime ...                │
│      └── SQLite store : anchors, EPs, edges, compiled IR  │
│                                                           │
│  Agent Hosts                                               │
│      ├── Codex / Claude Code / OpenClaw -> MCP or CLI     │
│      └── ChatGPT Actions -> REST/OpenAPI                  │
└───────────────────────────────────────────────────────────┘
```

The kernel should remain importable as a Python library so tests and future services can bypass HTTP.

---

## 4. Core Domain Model

### 4.1 MemoryEvent

`MemoryEvent` is the canonical write input. Everything external enters the system as an event.

```ts
type MemoryEvent = {
  event_id?: string
  idempotency_key?: string

  source: {
    type:
      | "chat"
      | "tool"
      | "file"
      | "app"
      | "browser"
      | "sensor"
      | "world_model"
      | "manual"
    provider: string
    uri?: string
    collection_id?: string
  }

  actor: {
    user_id?: string
    agent_id?: string
    role: "user" | "assistant" | "tool" | "system" | "device" | "app"
  }

  payload: {
    text?: string
    json?: Record<string, unknown>
    binary_ref?: string
    modality?: "text" | "image" | "audio" | "video" | "spatial" | "multimodal"
    content_hash?: string
  }

  time: {
    observed_at: string
    valid_at?: string
    invalid_at?: string
    referenced_date?: string
    relative_date?: string
  }

  scope: {
    user_id?: string
    project_id?: string
    workspace_id?: string
    session_id?: string
    thread_id?: string
    app_id?: string
  }

  permissions: {
    visibility: "private" | "project" | "team" | "public"
    can_train?: boolean
    can_export?: boolean
    can_sync_cloud?: boolean
    retention?: "ephemeral" | "session" | "durable" | "archival"
  }

  metadata?: Record<string, unknown>
}
```

Required fields:

- `source.type`
- `source.provider`
- `actor.role`
- one of `payload.text`, `payload.json`, or `payload.binary_ref`
- `time.observed_at`
- `permissions.visibility`

Idempotency:

- If `idempotency_key` is provided, repeated ingests must return the same resulting IDs.
- If absent, the runtime computes a stable key from `source`, `payload.content_hash`, and `time.observed_at`.

### 4.2 Anchor

`Anchor` is the immutable evidence root.

```ts
type Anchor = {
  anchor_id: string
  source_type: string
  source_uri?: string
  content_hash: string
  summary?: string
  raw_snippet?: string
  timestamp: string
  metadata: Record<string, unknown>
  created_at: string
}
```

Rules:

- Anchors are append-only.
- Anchors may store redacted snippets, but must keep `content_hash`.
- Full raw content may remain in MemoryCollector artifacts if HMS is configured for snippet-only evidence.

### 4.3 ExperiencePacket

`ExperiencePacket` is the atomic state unit. It maps directly to HMS EP.

```ts
type ExperiencePacket = {
  case_id: string
  anchor_id?: string
  scale: "micro" | "meso" | "macro" | "intent_field" | "skill_seed"

  u_trigger?: string
  b_background: Record<string, unknown>
  a_action?: string
  y_outcome?: string
  r_reward: {
    score?: number
    source?: "user_feedback" | "auto_verify" | "heuristic" | "model"
    notes?: string
  }
  k_constraints: string[]

  parent_case_id?: string
  version: number
  version_parent_id?: string
  is_current: boolean

  status: "active" | "revoked" | "superseded" | "archived"
  revoked_reason?: string

  time: {
    started_at?: string
    settled_at: string
    updated_at: string
    valid_at?: string
    invalid_at?: string
    referenced_date?: string
    relative_date?: string
  }

  retrieval: {
    importance_score: number
    confidence: number
    persistence: number
    entity_mentions: string[]
    embedding_ref?: string
  }

  pi_projection?: {
    pre: string[]
    act: string[]
    eff: string[]
    gov: string[]
    ref: string[]
    backend: "heuristic" | "llm" | "manual"
  }

  governance?: {
    hypotheses?: object[]
    objections?: object[]
    resolutions?: object[]
    decision_roles?: Record<string, string>
  }

  source_event_ids: string[]
  metadata?: Record<string, unknown>
}
```

Mapping from event to EP:

| EP field | Event source |
| --- | --- |
| `u_trigger` | user request, device observation, tool trigger, app event title |
| `b_background` | scope, source, environment, prior state, file path, pose, app metadata |
| `a_action` | assistant/tool/app/device action, or normalized app record text |
| `y_outcome` | tool result, user feedback, state delta, extracted memory record |
| `r_reward` | explicit feedback, verification result, outcome status heuristic |
| `k_constraints` | permissions, safety rules, user constraints, app policies |

### 4.4 CaseEdge

```ts
type CaseEdge = {
  edge_id: string
  source_case_id: string
  target_case_id: string
  edge_type: "temporal" | "causal" | "revision" | "conflict" | "use" | "distill"
  weight: number
  edge_confidence: number
  valid_at?: string
  invalid_at?: string
  expired_at?: string
  metadata: Record<string, unknown>
  created_at: string
}
```

Edge semantics:

| Edge | Meaning | Trigger |
| --- | --- | --- |
| `temporal` | A happened before B | ingest order or timestamps |
| `causal` | A's effect is B's precondition | `jaccard(Eff(A), Pre(B)) >= tau_causal` |
| `revision` | B supersedes A | same entity/topic with explicit correction |
| `conflict` | A and B contradict | same entity/topic, incompatible values, no supersede signal |
| `use` | B relies on A as evidence | `Ref(B)` includes A anchor or enough entity overlap |
| `distill` | B is distilled from A | fractal/skill/intent promotion |

### 4.5 ContextBundle

`ContextBundle` is the canonical read output for agents.

```ts
type ContextBundle = {
  compile_id: string
  query: string
  consumer: ConsumerDescriptor
  token_budget: number
  token_used: number

  prompt_block?: string

  context_ir: {
    facts: ContextItem[]
    episodes: ContextItem[]
    preferences: ContextItem[]
    constraints: ContextItem[]
    skills: ContextItem[]
    audit_token: Record<string, unknown>
  }

  source_case_ids: string[]

  evidence: EvidenceRef[]
  obligations: string[]
  diagnostics?: {
    selected_cases: number
    total_candidates: number
    retrieval_mode: string
    warnings: RuntimeWarning[]
  }
}

type ContextItem = {
  payload: string | Record<string, unknown>
  source_case_id?: string
  witnesses?: EvidenceRef[]
  gloss?: string
  obligations?: string[]
  confidence?: number
  importance?: number
}

type EvidenceRef = {
  anchor_id: string
  source_uri?: string
  source_type?: string
  raw_snippet?: string
  content_hash?: string
}
```

---

## 5. Runtime Operations

The runtime must support six task families:

| Operation | Purpose | Primary consumers |
| --- | --- | --- |
| Ingest | write events into memory | all agents, apps |
| Compile | produce task-ready state | Codex, cc, OpenClaw, ChatGPT |
| Recall | search or browse memory candidates | agents, apps |
| Verify | trace claim or case back to evidence | agents, audit UI |
| Revoke | invalidate memory without deleting evidence | user, agent with approval |
| Handoff | export/import portable state | agent migration, multi-agent |
| Feedback | update reward/confidence after outcome | agents |
| Distill | produce skills and higher-level abstractions | agents, runtime maintenance |

### 5.1 Ingest Lifecycle

```text
External event
  -> validate schema
  -> normalize scope and permissions
  -> create/reuse Anchor
  -> create one or more micro EPs
  -> compute importance/confidence/date fields
  -> compute PiProjection
  -> build temporal/use/causal/revision/conflict edges
  -> optional fractal promotion
  -> return event_id, anchor_id, case_ids
```

### 5.2 Compile Lifecycle

```text
CompileRequest
  -> resolve consumer profile
  -> resolve scope
  -> retrieve active candidate EPs
  -> apply query intent analysis
  -> score with lexical, temporal, entity, graph, importance, confidence signals
  -> apply CASR coverage selection
  -> apply source caps and token budget
  -> render ContextIR and optional prompt block
  -> attach witnesses and obligations
  -> persist compiled state
  -> return ContextBundle
```

### 5.3 Revoke Lifecycle

```text
RevokeRequest
  -> verify actor permission
  -> set case.status = revoked
  -> set revoked_reason and invalid_at
  -> cascade to causal/use dependents if requested
  -> keep anchor intact
  -> write revocation EP and edge
```

### 5.4 Handoff Lifecycle

```text
Export
  -> select cases by scope
  -> include edges, anchors, principles, compiled summaries
  -> redact evidence if requested
  -> emit signed package with schema_version

Import
  -> validate schema_version and checksum
  -> map foreign IDs to local IDs
  -> insert anchors/cases/edges idempotently
  -> report conflicts and skipped records
```

---

## 6. Consumer Profiles

### 6.1 ConsumerDescriptor

```ts
type ConsumerDescriptor = {
  agent: "codex" | "claude_code" | "openclaw" | "chatgpt" | string
  surface: "mcp" | "cli" | "rest" | "sdk"
  task_type?:
    | "coding"
    | "research"
    | "planning"
    | "chat"
    | "app_action"
    | "embodied_control"
    | "world_model_update"
  context_format?: "prompt_block" | "context_ir" | "json" | "tool_plan"
  max_tool_calls?: number
  supports_streaming?: boolean
  supports_files?: boolean
}
```

### 6.2 Codex Profile

Defaults:

```json
{
  "agent": "codex",
  "surface": "mcp",
  "task_type": "coding",
  "context_format": "prompt_block",
  "supports_files": true,
  "supports_streaming": false
}
```

Behavior:

- Prefer project-scoped memory.
- Return concise prompt block plus evidence IDs.
- Include file paths, prior decisions, test commands, unresolved risks.
- Avoid long raw transcripts unless requested.
- After successful task completion, agent may call `memory_feedback` or `memory_ingest`.

### 6.3 Claude Code / cc Profile

Defaults:

```json
{
  "agent": "claude_code",
  "surface": "mcp",
  "task_type": "coding",
  "context_format": "prompt_block",
  "supports_files": true
}
```

Behavior:

- Same as Codex.
- Prefer MCP tools over handwritten local scripts.
- Support handoff import/export for cross-agent continuity.

### 6.4 OpenClaw Profile

Defaults:

```json
{
  "agent": "openclaw",
  "surface": "mcp",
  "task_type": "app_action",
  "context_format": "json",
  "supports_streaming": true
}
```

Behavior:

- Capability discovery must include channels, tools, required credentials, and permission scope.
- Prefer structured JSON over prose prompt blocks.
- Support explicit channel/app attribution.

### 6.5 ChatGPT Profile

Defaults:

```json
{
  "agent": "chatgpt",
  "surface": "rest",
  "task_type": "chat",
  "context_format": "prompt_block",
  "supports_streaming": false
}
```

Behavior:

- Use OpenAPI Actions.
- Expose only safe endpoints by default: compile, ingest, evidence, capabilities.
- Require explicit user confirmation before revocation, handoff export, or broad app collection.
- Keep responses small enough for Actions payload limits.

---

## 7. REST API

Base URL:

```text
http://127.0.0.1:9777/v1
```

### 7.1 Health

```http
GET /v1/health
```

Response:

```json
{
  "ok": true,
  "service": "agent-memory-runtime",
  "version": "0.1.0",
  "store": {
    "backend": "sqlite",
    "path": ".hms/state.db"
  }
}
```

### 7.2 Capabilities

```http
GET /v1/capabilities
```

Response:

```json
{
  "schema_version": "memory-runtime.v1",
  "operations": [
    "ingest",
    "compile",
    "recall",
    "verify",
    "revoke",
    "feedback",
    "handoff_export",
    "handoff_import",
    "distill"
  ],
  "surfaces": ["rest", "mcp", "cli", "python_sdk"],
  "consumers": ["codex", "claude_code", "openclaw", "chatgpt"],
  "limits": {
    "max_batch_events": 100,
    "default_token_budget": 4096,
    "max_token_budget": 20000
  },
  "features": {
    "anchor_evidence": true,
    "experience_packets": true,
    "typed_edges": true,
    "fractal_promotion": true,
    "context_ir": true,
    "prompt_block": true,
    "handoff": true,
    "world_observation": true
  }
}
```

### 7.3 Ingest Events

```http
POST /v1/events/ingest
```

Request:

```json
{
  "events": [
    {
      "idempotency_key": "codex:session-1:turn-8",
      "source": {
        "type": "chat",
        "provider": "codex",
        "uri": "codex://session/session-1"
      },
      "actor": {
        "agent_id": "codex",
        "role": "assistant"
      },
      "payload": {
        "text": "Fixed the provider profile selector bug and verified tests.",
        "modality": "text"
      },
      "time": {
        "observed_at": "2026-06-07T12:00:00Z"
      },
      "scope": {
        "user_id": "local-user",
        "project_id": "MemoryCollector",
        "session_id": "session-1"
      },
      "permissions": {
        "visibility": "project",
        "can_export": true,
        "retention": "durable"
      }
    }
  ],
  "options": {
    "build_edges": true,
    "promote_fractal": true,
    "return_cases": true
  }
}
```

Response:

```json
{
  "ok": true,
  "ingested": [
    {
      "event_id": "evt_01HX...",
      "anchor_id": "anc_8f1a...",
      "case_ids": ["case_4c1..."],
      "created": true,
      "deduplicated": false
    }
  ],
  "cases": [
    {
      "case_id": "case_4c1...",
      "scale": "micro",
      "status": "active",
      "u_trigger": "codex assistant turn",
      "a_action": "Fixed the provider profile selector bug and verified tests."
    }
  ],
  "warnings": []
}
```

### 7.4 Compile Memory

```http
POST /v1/memory/compile
```

Request:

```json
{
  "query": "What project constraints and recent decisions should Codex know before editing MemoryCollector integrations?",
  "consumer": {
    "agent": "codex",
    "surface": "mcp",
    "task_type": "coding",
    "context_format": "prompt_block"
  },
  "scope": {
    "user_id": "local-user",
    "project_id": "MemoryCollector"
  },
  "token_budget": 4096,
  "options": {
    "require_evidence": true,
    "include_obligations": true,
    "include_prompt_block": true,
    "include_context_ir": true,
    "include_diagnostics": true
  }
}
```

Response:

```json
{
  "compile_id": "cmp_01HX...",
  "query": "What project constraints and recent decisions should Codex know before editing MemoryCollector integrations?",
  "token_budget": 4096,
  "token_used": 1240,
  "prompt_block": "# Memory Context\n\n## Current Facts\n- MemoryCollector is local-first...\n\n## Active Constraints\n- Do not mix app connectors with web LLM browser automation...",
  "context_ir": {
    "facts": [
      {
        "payload": "MemoryCollector keeps web LLM migration and external app collection as separate capability groups.",
        "source_case_id": "case_1",
        "witnesses": [{"anchor_id": "anc_1"}],
        "confidence": 0.94
      }
    ],
    "episodes": [],
    "preferences": [],
    "constraints": [],
    "skills": [],
    "audit_token": {
      "compile_id": "cmp_01HX...",
      "compiler": "hms-v40",
      "compiled_at": "2026-06-07T12:05:00Z"
    }
  },
  "source_case_ids": ["case_1"],
  "evidence": [
    {
      "anchor_id": "anc_1",
      "source_uri": "file://MemoryCollector/README.md",
      "source_type": "file",
      "raw_snippet": "External app connectors write normalized records..."
    }
  ],
  "obligations": [
    "Treat evidence snippets as local private data unless explicitly exported."
  ],
  "diagnostics": {
    "selected_cases": 12,
    "total_candidates": 160,
    "retrieval_mode": "casr+source_lifted",
    "warnings": []
  }
}
```

### 7.5 Recall Memory

`recall` is a lower-level retrieval endpoint. Agents should prefer `compile` unless they need candidate browsing.

```http
POST /v1/memory/recall
```

Request:

```json
{
  "query": "Notion recursive extraction",
  "scope": {
    "project_id": "MemoryCollector"
  },
  "top_k": 10,
  "filters": {
    "scale": ["micro", "meso", "skill_seed"],
    "status": ["active"],
    "source_type": ["app", "file", "chat"],
    "since": "2026-05-01T00:00:00Z"
  },
  "include": {
    "evidence": true,
    "edges": true,
    "pi_projection": false
  }
}
```

Response:

```json
{
  "results": [
    {
      "case_id": "case_123",
      "score": 0.91,
      "scale": "micro",
      "summary": "Notion connector supports recursive block extraction.",
      "status": "active",
      "evidence": [{"anchor_id": "anc_123"}],
      "edges": []
    }
  ]
}
```

### 7.6 Verify Evidence

```http
POST /v1/memory/verify
```

Request by case:

```json
{
  "case_id": "case_123",
  "include_anchor": true,
  "include_pi_projection": true,
  "include_neighbors": true
}
```

Request by claim:

```json
{
  "claim": "MemoryCollector uses CDP-first browser automation.",
  "scope": {
    "project_id": "MemoryCollector"
  },
  "top_k": 5
}
```

Response:

```json
{
  "ok": true,
  "case": {
    "case_id": "case_123",
    "status": "active",
    "scale": "micro"
  },
  "anchor": {
    "anchor_id": "anc_123",
    "source_uri": "file://MemoryCollector/README.md",
    "content_hash": "sha256:..."
  },
  "pi_projection": {
    "pre": [],
    "act": ["cdp", "automation"],
    "eff": ["verified"],
    "gov": ["local-first"],
    "ref": ["memorycollector"]
  },
  "neighbors": [
    {
      "edge_id": "edge_1",
      "edge_type": "revision",
      "source_case_id": "case_123",
      "target_case_id": "case_044"
    }
  ]
}
```

### 7.7 Revoke Case

```http
POST /v1/memory/revoke
```

Request:

```json
{
  "case_id": "case_123",
  "reason": "The provider status is outdated.",
  "actor": {
    "user_id": "local-user",
    "agent_id": "codex"
  },
  "cascade": {
    "enabled": true,
    "edge_types": ["causal", "use"]
  },
  "create_revision_event": true
}
```

Response:

```json
{
  "ok": true,
  "revoked_case_id": "case_123",
  "cascaded_case_ids": ["case_456"],
  "revision_case_id": "case_789"
}
```

Safety:

- MCP tools should mark revoke as destructive-ish and require agent host confirmation if available.
- ChatGPT Actions should not expose revoke by default.

### 7.8 Feedback

```http
POST /v1/memory/feedback
```

Request:

```json
{
  "case_id": "case_123",
  "outcome": "success",
  "reward_score": 1.0,
  "reward_source": "auto_verify",
  "notes": "The recalled context led to the correct implementation.",
  "source_event_id": "evt_789"
}
```

Response:

```json
{
  "ok": true,
  "case_id": "case_123",
  "updated_reward_score": 1.0,
  "distillation_queued": true
}
```

### 7.9 Handoff Export

```http
POST /v1/handoff/export
```

Request:

```json
{
  "scope": {
    "project_id": "MemoryCollector",
    "user_id": "local-user"
  },
  "format": "memory_runtime_package",
  "include": {
    "anchors": true,
    "raw_snippets": false,
    "cases": true,
    "edges": true,
    "compiled_states": true,
    "principles": true
  },
  "redaction": {
    "mode": "hash_only",
    "strip_private_paths": true
  }
}
```

Response:

```json
{
  "package_id": "pkg_01HX...",
  "schema_version": "memory-runtime-package.v1",
  "created_at": "2026-06-07T12:30:00Z",
  "counts": {
    "anchors": 120,
    "cases": 240,
    "edges": 380
  },
  "package": {
    "metadata": {},
    "anchors": [],
    "cases": [],
    "edges": []
  }
}
```

### 7.10 Handoff Import

```http
POST /v1/handoff/import
```

Request:

```json
{
  "package": {
    "schema_version": "memory-runtime-package.v1",
    "metadata": {},
    "anchors": [],
    "cases": [],
    "edges": []
  },
  "options": {
    "deduplicate": true,
    "preserve_foreign_ids": false,
    "on_conflict": "keep_both"
  }
}
```

Response:

```json
{
  "ok": true,
  "imported": {
    "anchors": 100,
    "cases": 220,
    "edges": 340
  },
  "skipped": {
    "anchors": 20,
    "cases": 10,
    "edges": 5
  },
  "conflicts": []
}
```

### 7.11 Distill

```http
POST /v1/memory/distill
```

Request:

```json
{
  "scope": {
    "project_id": "MemoryCollector"
  },
  "target": "skill_seed",
  "min_examples": 3,
  "min_success_rate": 0.5,
  "dry_run": false
}
```

Response:

```json
{
  "ok": true,
  "created_case_ids": ["case_skill_1"],
  "candidates": [
    {
      "name": "provider_profile_update_workflow",
      "success_rate": 0.82,
      "source_case_ids": ["case_1", "case_2", "case_3"]
    }
  ]
}
```

---

## 8. MCP Tool Surface

The MCP server should wrap the REST kernel. Tool names use `memory_*` to avoid collisions.

### 8.1 Tool List

| Tool | Purpose |
| --- | --- |
| `memory_capabilities` | discover operations and limits |
| `memory_ingest` | write MemoryEvent batch |
| `memory_compile` | compile task-ready context |
| `memory_recall` | browse memory candidates |
| `memory_verify` | trace case or claim to evidence |
| `memory_feedback` | update reward/outcome |
| `memory_handoff_export` | export portable package |
| `memory_handoff_import` | import portable package |
| `memory_distill` | create skill seeds or higher abstractions |
| `memory_revoke` | revoke/supersede memory; gated |

### 8.2 `memory_compile`

Input schema:

```json
{
  "type": "object",
  "required": ["query"],
  "properties": {
    "query": {"type": "string"},
    "agent": {
      "type": "string",
      "enum": ["codex", "claude_code", "openclaw", "chatgpt"]
    },
    "task_type": {
      "type": "string",
      "enum": ["coding", "research", "planning", "chat", "app_action", "embodied_control"]
    },
    "project_id": {"type": "string"},
    "session_id": {"type": "string"},
    "token_budget": {"type": "integer", "default": 4096},
    "output_format": {
      "type": "string",
      "enum": ["prompt_block", "context_ir", "json", "tool_plan"],
      "default": "prompt_block"
    },
    "require_evidence": {"type": "boolean", "default": true}
  }
}
```

MCP result:

```json
{
  "content": [
    {
      "type": "text",
      "text": "# Memory Context\n..."
    }
  ],
  "structuredContent": {
    "compile_id": "cmp_...",
    "source_case_ids": ["case_..."],
    "evidence": [{"anchor_id": "anc_..."}],
    "token_used": 1200
  }
}
```

### 8.3 `memory_ingest`

Input schema:

```json
{
  "type": "object",
  "required": ["events"],
  "properties": {
    "events": {
      "type": "array",
      "items": {"$ref": "#/$defs/MemoryEvent"}
    },
    "build_edges": {"type": "boolean", "default": true},
    "promote_fractal": {"type": "boolean", "default": true}
  }
}
```

Agent usage:

- Codex/cc call this after a task is solved and worth remembering.
- OpenClaw calls this when a channel/plugin action produces durable user context.
- ChatGPT should call REST equivalent only after user consent in the Action instructions.

### 8.4 `memory_verify`

Input schema:

```json
{
  "type": "object",
  "properties": {
    "case_id": {"type": "string"},
    "claim": {"type": "string"},
    "project_id": {"type": "string"},
    "include_anchor": {"type": "boolean", "default": true},
    "include_neighbors": {"type": "boolean", "default": true}
  },
  "anyOf": [
    {"required": ["case_id"]},
    {"required": ["claim"]}
  ]
}
```

### 8.5 MCP Error Behavior

MCP tools should return structured errors instead of throwing where possible:

```json
{
  "ok": false,
  "error": {
    "code": "MEMORY_SCOPE_REQUIRED",
    "message": "project_id or user_id is required for this operation",
    "retryable": false,
    "user_action_required": false
  }
}
```

---

## 9. CLI Surface

The CLI mirrors the runtime contract for repo-mounted agents.

### 9.1 Commands

```powershell
python -m memorycollector.cli memory-runtime capabilities --json
python -m memorycollector.cli memory-runtime ingest --events events.json
python -m memorycollector.cli memory-runtime compile --query "..." --agent codex --project MemoryCollector --budget 4096
python -m memorycollector.cli memory-runtime recall --query "..." --top-k 10 --json
python -m memorycollector.cli memory-runtime verify --case-id case_123 --json
python -m memorycollector.cli memory-runtime feedback --case-id case_123 --outcome success --reward 1.0
python -m memorycollector.cli memory-runtime handoff-export --project MemoryCollector --out package.json
python -m memorycollector.cli memory-runtime handoff-import --package package.json
```

### 9.2 Agent Bootstrap

`capabilities --json` should include a block agents can consume:

```json
{
  "memory_runtime": {
    "available": true,
    "preferred_surface": "mcp",
    "fallback_surface": "cli",
    "commands": {
      "compile": "python -m memorycollector.cli memory-runtime compile --query <query> --agent <agent>",
      "ingest": "python -m memorycollector.cli memory-runtime ingest --events <file>"
    },
    "local_endpoint": "http://127.0.0.1:9777/v1"
  }
}
```

---

## 10. SDK Surface

### 10.1 Python

```python
from memory_runtime import MemoryRuntimeClient

client = MemoryRuntimeClient("http://127.0.0.1:9777/v1")

bundle = client.compile(
    query="What should I know before editing integrations?",
    consumer={"agent": "codex", "surface": "sdk", "task_type": "coding"},
    scope={"project_id": "MemoryCollector"},
    token_budget=4096,
)

print(bundle.prompt_block)
```

### 10.2 TypeScript

```ts
import { MemoryRuntimeClient } from "@memorycollector/runtime";

const client = new MemoryRuntimeClient({ baseUrl: "http://127.0.0.1:9777/v1" });

const bundle = await client.compile({
  query: "What does the user prefer about memory migration?",
  consumer: { agent: "chatgpt", surface: "sdk", task_type: "chat" },
  scope: { user_id: "local-user" },
  token_budget: 3000,
});
```

SDKs should be generated from the OpenAPI spec after the REST schema stabilizes.

---

## 11. ChatGPT Actions Contract

ChatGPT should receive a restricted OpenAPI surface:

```text
GET  /v1/capabilities
POST /v1/memory/compile
POST /v1/events/ingest
POST /v1/memory/verify
```

Do not expose by default:

- `revoke`
- `handoff_export`
- broad app collection
- raw evidence dumps

### 11.1 ChatGPT Action Guidance

The Action instructions should say:

```text
Use memory_compile before answering when the user asks about prior project
context, durable preferences, ongoing work, or decisions. Do not call ingest
unless the user explicitly asks you to remember something or a task outcome is
clearly durable. Do not expose raw snippets unless needed for verification.
```

### 11.2 Minimal OpenAPI Shape

```yaml
openapi: 3.1.0
info:
  title: Agent Memory Runtime
  version: 0.1.0
servers:
  - url: http://127.0.0.1:9777/v1
paths:
  /memory/compile:
    post:
      operationId: compileMemory
      summary: Compile relevant memory into a task-ready context bundle.
  /events/ingest:
    post:
      operationId: ingestMemoryEvents
      summary: Store durable memory events after user approval.
  /memory/verify:
    post:
      operationId: verifyMemory
      summary: Verify a memory case or claim against stored evidence.
  /capabilities:
    get:
      operationId: getMemoryCapabilities
      summary: List runtime capabilities and limits.
```

---

## 12. MemoryCollector Bridge V2

The current bridge shape is intentionally small:

```python
class MemoryArchitecture(Protocol):
    def ingest(self, records: list[dict[str, object]]) -> list[str]: ...
    def query(self, query: str, *, top_k: int = 10) -> list[MemoryResult]: ...
    def status(self) -> dict[str, object]: ...
```

V2 should preserve compatibility and add runtime-native methods.

### 12.1 Protocol

```python
class MemoryRuntimeArchitecture(Protocol):
    def ingest_events(
        self,
        events: list[dict[str, object]],
        *,
        build_edges: bool = True,
        promote_fractal: bool = True,
    ) -> dict[str, object]:
        ...

    def ingest_records(
        self,
        records: list[dict[str, object]],
        *,
        source_adapter: str = "memorycollector",
    ) -> dict[str, object]:
        ...

    def compile(
        self,
        query: str,
        *,
        consumer: dict[str, object] | None = None,
        scope: dict[str, object] | None = None,
        token_budget: int = 4096,
        output_format: str = "prompt_block",
    ) -> dict[str, object]:
        ...

    def recall(
        self,
        query: str,
        *,
        top_k: int = 10,
        filters: dict[str, object] | None = None,
    ) -> list[MemoryResult]:
        ...

    def verify(
        self,
        *,
        case_id: str | None = None,
        claim: str | None = None,
        scope: dict[str, object] | None = None,
    ) -> dict[str, object]:
        ...

    def feedback(
        self,
        case_id: str,
        *,
        outcome: str,
        reward_score: float | None = None,
        notes: str | None = None,
    ) -> dict[str, object]:
        ...

    def status(self) -> dict[str, object]:
        ...
```

### 12.2 Adapter From IntegrationRecord

`IntegrationRecord` maps into `MemoryEvent` like this:

| IntegrationRecord | MemoryEvent |
| --- | --- |
| `source_id` | `source.provider` and `scope.app_id` |
| `record_id` | `source.uri` or metadata |
| `title` | `payload.json.title` and trigger hint |
| `text` | `payload.text` |
| `created_at` | `time.observed_at` and optionally `time.valid_at` |
| `url` | `source.uri` |
| `metadata` | `metadata` |

Example:

```json
{
  "source": {
    "type": "app",
    "provider": "notion",
    "uri": "https://notion.so/page/abc"
  },
  "actor": {
    "role": "app"
  },
  "payload": {
    "text": "Page content...",
    "json": {
      "title": "PhD application notes",
      "record_id": "abc"
    },
    "modality": "text"
  },
  "time": {
    "observed_at": "2026-06-07T10:00:00Z"
  },
  "scope": {
    "app_id": "notion"
  },
  "permissions": {
    "visibility": "private",
    "can_export": false,
    "retention": "durable"
  }
}
```

### 12.3 Backward Compatibility

- Existing `ingest(records)` calls become `ingest_records(records)`.
- Existing `query(query, top_k)` calls become `recall(query, top_k)`.
- `status()` remains unchanged.
- `MemoryBridge.push_records()` remains as a no-op-safe wrapper.

---

## 13. HMS Runtime Extensions

HMS already has `POST /ingest`, `POST /compile`, `POST /verify/{case_id}`, `POST /rollback/{case_id}`, and handoff routes. The runtime layer should add a stable `/v1` facade rather than exposing benchmark-shaped requests.

### 13.1 Required Facade Methods

```python
class AgentMemoryRuntime:
    def ingest_events(self, events: list[MemoryEvent], options: IngestOptions) -> IngestResponse:
        ...

    def compile_memory(self, request: CompileRequest) -> ContextBundle:
        ...

    def recall_memory(self, request: RecallRequest) -> RecallResponse:
        ...

    def verify_memory(self, request: VerifyRequest) -> VerifyResponse:
        ...

    def revoke_memory(self, request: RevokeRequest) -> RevokeResponse:
        ...

    def feedback(self, request: FeedbackRequest) -> FeedbackResponse:
        ...

    def export_handoff(self, request: HandoffExportRequest) -> HandoffPackage:
        ...

    def import_handoff(self, request: HandoffImportRequest) -> HandoffImportResponse:
        ...
```

### 13.2 Store Additions

The current HMS SQLite schema is close to sufficient. V1 may need small additions:

| Need | Proposed field/table |
| --- | --- |
| External event idempotency | `events` table or `anchors.metadata_json.idempotency_key` |
| Permission scope | `cases.background_json.scope` initially; later `memory_scopes` table |
| Consumer-specific compile history | `compiled_states.query_context` already sufficient |
| Binary/media references | `anchors.metadata_json.binary_ref` |
| World/spatial state | `cases.background_json.world_observation` |

Avoid schema churn in V1 by storing most new data in JSON fields until access patterns stabilize.

---

## 14. World Model, Mobile, And Embodied Extensions

These systems should not get a separate memory architecture. They should use the same event model with extra structured payloads.

### 14.1 WorldObservation

```ts
type WorldObservation = {
  event_id?: string
  frame_id?: string
  pose?: {
    x: number
    y: number
    z?: number
    yaw?: number
    pitch?: number
    roll?: number
    coordinate_frame?: string
  }
  entities: {
    entity_id: string
    type: string
    label?: string
    state?: Record<string, unknown>
    affordances?: string[]
    confidence: number
  }[]
  action_context?: {
    command?: string
    policy_id?: string
    result?: "success" | "failure" | "partial" | "unknown"
    reward?: number
  }
  safety?: {
    constraints: string[]
    violations?: string[]
  }
}
```

Embedding in `MemoryEvent`:

```json
{
  "source": {
    "type": "sensor",
    "provider": "robot_local_world_model"
  },
  "actor": {
    "role": "device",
    "agent_id": "mobile_robot_1"
  },
  "payload": {
    "modality": "spatial",
    "json": {
      "world_observation": {
        "pose": {"x": 1.2, "y": 3.4, "yaw": 90},
        "entities": [
          {
            "entity_id": "cup_1",
            "type": "cup",
            "state": {"location": "table"},
            "affordances": ["graspable"],
            "confidence": 0.91
          }
        ]
      }
    }
  },
  "time": {"observed_at": "2026-06-07T12:00:00Z"},
  "permissions": {"visibility": "private", "retention": "session"}
}
```

EP mapping:

```text
u_trigger      = observation trigger or command
b_background   = pose, scene, active policy, safety constraints
a_action       = robot/app action if present
y_outcome      = world state delta or action result
r_reward       = action_context.reward / result
k_constraints  = safety.constraints + permission constraints
```

### 14.2 Action-Aware Compile

For embodied control, compile output should be structured:

```json
{
  "context_ir": {
    "facts": [],
    "constraints": [
      {
        "payload": "Do not move through blocked doorway.",
        "witnesses": [{"anchor_id": "anc_door"}]
      }
    ],
    "episodes": [
      {
        "payload": {
          "prior_action": "navigate_to_table",
          "outcome": "failed",
          "reason": "chair blocked path"
        }
      }
    ],
    "skills": [
      {
        "payload": {
          "name": "avoid_blocked_path",
          "trigger": "navigation obstruction"
        }
      }
    ]
  },
  "obligations": [
    "Use safety constraints as hard constraints, not suggestions."
  ]
}
```

---

## 15. Security, Privacy, And Permissions

### 15.1 Visibility

| Visibility | Meaning |
| --- | --- |
| `private` | only local user; default for personal memory |
| `project` | available to agents working in a project |
| `team` | exportable to team-scoped handoff if configured |
| `public` | safe for docs/examples |

### 15.2 Sensitive Data Handling

Rules:

- Raw browser captures stay in MemoryCollector runtime artifacts unless explicitly pushed.
- HMS can store snippets, hashes, and metadata without full raw content.
- ChatGPT Actions should receive compiled context, not raw stores.
- MCP tools should surface evidence IDs by default and snippets only when requested.
- Handoff export defaults to `hash_only` redaction for private anchors.

### 15.3 Authorization Model

V1 local mode:

- Bind server to `127.0.0.1`.
- Optional bearer token via `MEMORY_RUNTIME_TOKEN`.
- CLI and MCP inherit local OS user trust.

Future shared mode:

- Add per-scope authorization.
- Add audit log for revoke/export/import.
- Add encrypted at-rest storage for private anchors.

---

## 16. Error Model

All surfaces should share error codes.

```ts
type RuntimeError = {
  code:
    | "MEMORY_INVALID_REQUEST"
    | "MEMORY_SCOPE_REQUIRED"
    | "MEMORY_PERMISSION_DENIED"
    | "MEMORY_NOT_FOUND"
    | "MEMORY_CONFLICT"
    | "MEMORY_BACKEND_UNAVAILABLE"
    | "MEMORY_USER_ACTION_REQUIRED"
    | "MEMORY_TOKEN_BUDGET_EXCEEDED"
    | "MEMORY_UNSUPPORTED_CONSUMER"
  message: string
  retryable: boolean
  user_action_required: boolean
  details?: Record<string, unknown>
}
```

REST error response:

```json
{
  "ok": false,
  "error": {
    "code": "MEMORY_SCOPE_REQUIRED",
    "message": "At least one scope field is required for compile.",
    "retryable": false,
    "user_action_required": false
  }
}
```

HTTP status mapping:

| Code | HTTP |
| --- | --- |
| `MEMORY_INVALID_REQUEST` | 400 |
| `MEMORY_SCOPE_REQUIRED` | 400 |
| `MEMORY_PERMISSION_DENIED` | 403 |
| `MEMORY_NOT_FOUND` | 404 |
| `MEMORY_CONFLICT` | 409 |
| `MEMORY_BACKEND_UNAVAILABLE` | 503 |
| `MEMORY_USER_ACTION_REQUIRED` | 409 |
| `MEMORY_TOKEN_BUDGET_EXCEEDED` | 400 |
| `MEMORY_UNSUPPORTED_CONSUMER` | 422 |

---

## 17. Versioning

### 17.1 Schema Versions

Use explicit version strings:

```text
memory-runtime.v1
memory-event.v1
experience-packet.v1
context-bundle.v1
memory-runtime-package.v1
```

### 17.2 Compatibility Rules

- Minor additions must be additive.
- Unknown JSON fields must be ignored by clients.
- Required fields cannot be removed in v1.
- MCP tool schemas and REST OpenAPI must be generated from the same source definitions.
- Handoff import must validate `schema_version`.

---

## 18. Implementation Plan

### Phase 0: Spec And Contract Tests

Deliverables:

- This design spec.
- Pydantic models for `MemoryEvent`, `CompileRequest`, `ContextBundle`, and errors.
- Contract tests for schema validation and sample payloads.

Acceptance:

- JSON examples in this spec validate against Pydantic models.
- Existing `MemoryBridge` tests still pass.

### Phase 1: REST Facade

Deliverables:

- `/v1/health`
- `/v1/capabilities`
- `/v1/events/ingest`
- `/v1/memory/compile`
- `/v1/memory/verify`

Acceptance:

- Can ingest a Codex event and compile a prompt block from it.
- Can ingest a MemoryCollector `IntegrationRecord` batch.
- Can verify returned `case_id` back to anchor evidence.

### Phase 2: MemoryBridge V2

Deliverables:

- `MemoryRuntimeArchitecture` protocol.
- HTTP client implementation.
- Backward-compatible `ingest/query/status` wrappers.
- CLI wiring from MemoryCollector.

Acceptance:

- Existing `push_records()` remains no-op safe.
- `push_records()` can map records to events and call runtime when configured.
- `compile()` returns a `ContextBundle`.

### Phase 3: MCP Server

Deliverables:

- MCP tool definitions for capabilities, ingest, compile, recall, verify, feedback.
- Local stdio launch command.
- Agent capability metadata.

Acceptance:

- Codex/cc/OpenClaw can discover `memory_compile`.
- `memory_compile` returns prompt text plus structured evidence IDs.
- Tool errors return structured error objects.

### Phase 4: ChatGPT OpenAPI

Deliverables:

- Restricted OpenAPI spec.
- Action instructions.
- Local token option.

Acceptance:

- ChatGPT can call compile and verify.
- Ingest requires user-approved instruction path.
- Revoke/handoff are not exposed by default.

### Phase 5: Feedback And Distillation

Deliverables:

- `/v1/memory/feedback`
- `/v1/memory/distill`
- skill seed read support in compile.

Acceptance:

- Successful repeated workflows can produce `skill_seed` cases.
- Compile can include relevant skill seeds for Codex/cc.

### Phase 6: World/Embodied Payloads

Deliverables:

- `WorldObservation` schema.
- Ingest mapping to EP background/action/outcome fields.
- Action-aware compile examples.

Acceptance:

- Can ingest spatial observations without schema hacks.
- Can compile constraints and prior action outcomes for a control task.

---

## 19. Test Strategy

### 19.1 Unit Tests

- Validate `MemoryEvent` required fields.
- Validate idempotency behavior.
- Validate IntegrationRecord to MemoryEvent mapping.
- Validate CompileRequest consumer defaults.
- Validate RuntimeError to HTTP status mapping.

### 19.2 Integration Tests

- Ingest event -> anchor exists -> EP exists -> compile returns source case.
- Ingest two related events -> causal/use edge exists where projection matches.
- Revoke case -> compile excludes revoked case by default.
- Handoff export -> import into empty store -> counts match.

### 19.3 Agent Surface Tests

- MCP `memory_capabilities` returns all advertised tools.
- MCP `memory_compile` returns text content and structuredContent.
- CLI compile returns prompt block by default and JSON with `--json`.
- ChatGPT OpenAPI validates with an OpenAPI parser.

### 19.4 Privacy Tests

- Private raw snippets are omitted when `raw_snippets=false`.
- ChatGPT profile cannot call revoke in restricted OpenAPI.
- Handoff hash-only redaction strips raw snippets.

---

## 20. Open Questions

1. Should local runtime live inside HMS repo, MemoryCollector repo, or as a small shared package?
2. Should MCP be implemented directly in Python or as a thin Node/TypeScript wrapper over REST?
3. Should ChatGPT Action access require a bearer token by default even on localhost?
4. Should MemoryCollector push full raw text into HMS, or snippets plus hashes only?
5. Should Codex/cc auto-ingest solved task summaries, or require explicit user/agent decision?
6. Should `project_id` be derived from cwd/repo root automatically in CLI/MCP mode?

Recommended defaults:

- Put V1 facade in MemoryCollector first because it already owns agent mounting and API composition.
- Use HMS as the kernel dependency behind the facade.
- Implement MCP as a thin wrapper over REST to keep behavior identical across surfaces.
- Require token only when binding beyond localhost.
- Push snippets plus hashes by default; allow full text for local-only scopes.
- Auto-ingest only high-signal solved task summaries, not every turn.
- Derive `project_id` from repo root when available, but let agents override it.

---

## 21. Final Shape

The interface should feel like this to an agent:

```text
1. Ask capabilities.
2. Compile memory for the current task.
3. Use the returned prompt block/context IR.
4. Verify evidence if a claim matters.
5. Ingest a durable task outcome when solved.
6. Add feedback so the runtime can distill future skills.
```

The system should feel like this internally:

```text
MemoryEvent
  -> Anchor
  -> ExperiencePacket
  -> CaseEdge graph
  -> Fractal/Skill/Intent promotion
  -> ContextBundle
  -> Agent action
  -> Feedback
  -> better future ContextBundle
```

This is the practical engineering route from memory collection to usable agent memory.

