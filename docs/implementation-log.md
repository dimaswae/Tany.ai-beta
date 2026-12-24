# Tany.AI — Implementation Log

---

## Milestone 1 — Baseline Protection & Knowledge Identity (P0)

- **Date:** 2026-12-23
- **Status:** Completed
- **Reference:** `docs/technical-audit.md` (baseline audit, P0 priority)

### Objective

Secure the existing knowledge index and citation identity before introducing LangGraph orchestration or Academic Planner workflows.

### Constraints Honored

- Existing `index/*.json` and `index/*.npy` (34 pairs, 784 chunks) were not modified or regenerated.
- Embedding model remains `models/gemini-embedding-001` (slug `gemini-embedding-001`).
- Existing tools (`cari_dokumen`, `daftar_dokumen`, `baca_halaman`) preserved.
- Streamlit interface layout not redesigned.
- `arsip/` not deleted.
- No LangGraph graph, IndoBERT, Academic Planner, or MCP implemented.
- No API keys or secrets logged or exposed.
- No new dependencies installed.

### Files Created

| File | Purpose |
|---|---|
| `index/manifest.json` | Persistent manifest mapping 34 index hashes to verified `doc_id`, `filename`, `title`, `category`, `source_path`, `pages`, `chunk_count`. New file; existing index pairs untouched. |
| `tany/__init__.py` | Package marker. |
| `tany/logging_utils.py` | Structured JSON logging configuration for `tany.*` loggers (no secrets). |
| `tany/knowledge.py` | Manifest loading, `Gudang` index loader without `raw_data`, exact document identity resolution, exact page lookup, configuration mismatch handling. |
| `tany/citations.py` | Citation number extraction and source mapping helpers. |
| `tany/fallback.py` | Fallback RAG core with safe query-rewrite error handling and structured-output fallback; moved `bersihkan`, `riwayat_ke_pesan`, `teks_pesan`, `Keluaran` from `app.py`. |
| `tany/validation.py` | Offline index/manifest validation logic. |
| `scripts/build_manifest.py` | Reproducible manifest builder (`--check` supported). Reads existing PDFs/index, never rewrites index JSON/NPY. |
| `scripts/validate_index.py` | Offline validation CLI (alignment, dims, dtype, normalization, manifest, optional raw_data cross-check). |
| `tests/test_index.py` | Index integrity, manifest completeness, identity without `raw_data`, exact page lookup tests. |
| `tests/test_behavior.py` | Citation mapping and fallback error-handling tests with mocked LLMs/retrievers. |
| `tests/test_app_baseline.py` | Headless app import and embedding-slug mismatch tests. |

### Files Modified

| File | Change |
|---|---|
| `app.py` | Uses `tany.knowledge.Gudang` with manifest (no `raw_data` hashing at runtime); `baca_halaman` delegates to exact page lookup; tool exceptions logged with safe message to LLM; agent failures logged before fallback; `jawab_sederhana` delegates to `tany.fallback`; citation mapping uses `tany.citations`; structured logging initialized. UI markup/logic otherwise unchanged. |
| `docs/technical-audit.md` | Added Section 9 with implemented changes, test results, remaining known issues. |

### Key Design Decisions

1. **Manifest location:** `index/manifest.json`; loader glob `*_gemini-embedding-001.json` does not match it. Original index pair files remain byte-identical.
2. **No invented metadata:** `title` is exactly the PDF filename stem; `category` is the `raw_data` subfolder; `doc_id` is the `Dxxx` prefix verified from filename; pages/chunk counts derived from existing JSON. Missing PDF matches would be `UNKNOWN` (none for current 34 docs).
3. **Exact identity only:** `baca_halaman` accepts exact `doc_id`, `filename`, `title`, or filename stem (case-insensitive, whitespace-normalized). Partial substrings are rejected to prevent cross-document merging.
4. **Backward compatibility:** `sumber` string format stays `"{title} hlm. {page}"`, citation numbering `[n]` and ordering preserved.
5. **Error visibility:** operational failures produce JSON log lines; user-facing messages remain generic and safe.

### Verification & Test Results

| Check | Command | Result |
|---|---|---|
| Offline index validation (with raw_data) | `.venv\Scripts\python.exe scripts\validate_index.py --raw-data raw_data` | OK — 34 documents, 784 chunks, dims 3072, 34 manifest entries |
| Offline index validation (no raw_data) | `.venv\Scripts\python.exe scripts\validate_index.py` | OK (warning raw_data absent) |
| Manifest reproducibility | `.venv\Scripts\python.exe scripts\build_manifest.py --check` | Up to date (34 documents) |
| Unit tests | `.venv\Scripts\python.exe -m unittest discover -s tests` | **26 tests, OK** (exit 0) |
| Existing index untouched | `git diff --name-only -- index` | empty |
| App import | headless subprocess with dummy `GEMINI_API_KEY` | IMPORT_OK; 34 docs, 784 chunks, 3 tools |

Test coverage summary:
- JSON/NPY row alignment (34/34), 3072 dims, float32, all rows normalized.
- Manifest completeness, unique doc IDs, pages/chunk counts equal JSON.
- Document identity resolved from manifest in temp directory without `raw_data`.
- Exact page lookup by doc ID/title/filename/case; substring/invalid page rejection; no cross-document merge.
- Citation extraction filters out-of-range; source mapping preserves number order; structured mapping filters invalid indices.
- Fallback: rewrite failure returns original query and logs warning; structured-output failure falls back to plain LLM; rewrite+structured both mocked (no external API).
- Index mismatch (unknown embedding slug) sets `config_error` and logs error.

### Known Issues / Remaining Technical Debt

- Live Gemini API behavior not verified in this milestone (tests use mocks only).
- Embedding retry still blocks 20 s per attempt; chat LLM calls have no retry/timeout policy.
- Agent-mode source list can show duplicate source lines for distinct `[n]` on the same page.
- `bersihkan()` marker truncation edge case and module-global `_pakai_task_type` unchanged.
- Retrieval remains fixed top-5 cosine without threshold/filter.
- README/notebook/`arsip/` still stale; `uji_prompt_v1.csv` still missing; `requirements.txt` remains unpinned.
- UI remains inline in `app.py`; only core logic extracted to `tany/`.
- PDF extraction text quality issues inherited from existing index.

### Deviations from Audit Plan

- Audit P1 planned full modularization (`config`, `ui`, `agent`, `knowledge`, `state`); under P0 only the pieces needed for testability and P0 fixes were extracted into `tany/` (`knowledge`, `logging_utils`, `citations`, `fallback`, `validation`) to avoid scope creep and UI changes.
- Manifest filename chose `index/manifest.json` rather than `src/tany/knowledge/manifest.json` from the proposed future structure, keeping the existing flat repo layout until the P1 restructure.
- No test framework dependency was added; tests use Python stdlib `unittest` instead of pytest since requirements were not to be changed/installed.

### Next Milestone (not started)

Proceeded to Milestone 2 — P1: Application Modularization.

---

## Milestone 2 — Application Modularization (P1)

- **Date:** 2026-12-23
- **Status:** Completed
- **Reference:** `docs/modularization.md`

### Objective

Separate UI, agent execution, and knowledge logic into maintainable packages (`agent/`, `ui/`, `tany/`, `planner/`) without changing chatbot behavior, model configuration, or indexes.

### Files Created

- `agent/__init__.py`, `agent/config.py`, `agent/llm.py`, `agent/tools.py`, `agent/runner.py`
- `ui/__init__.py`, `ui/styles.py`, `ui/chat.py`
- `planner/__init__.py` (placeholder only)
- `tests/test_modularization.py`
- `docs/modularization.md`

### Files Modified

- `app.py` (602 lines -> 113 lines thin entry point with backward-compatible wrappers)
- `docs/implementation-log.md`

### Verification & Test Results

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`: **31 tests, OK** (15.545s, exit 0).
- `git diff --name-only -- index`: empty (`index/` and `index/manifest.json` untouched).
- No new dependencies added; no LangGraph, IndoBERT, MCP, or planner workflow implemented.

### Next Milestone (not started)

Proceeded to Milestone 3 — P2: LangGraph Orchestrator Foundation.

---

## Milestone 3 — LangGraph Orchestrator Foundation (P2)

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/langgraph-orchestrator.md`

### Objective

Wrap the agent execution loop in a single LangGraph `StateGraph` orchestrator while preserving existing tools, fallback behavior, citations, UI separation, and indexes.

### Files Created

- `agent/graph/__init__.py`, `agent/graph/state.py`, `agent/graph/nodes.py`, `agent/graph/workflow.py`
- `tests/test_langgraph.py`
- `docs/langgraph-orchestrator.md`

### Files Modified

- `agent/runner.py` (`jawab()` delegates to `run_graph()`)
- `requirements.txt` (explicitly pinned existing `langgraph==1.2.25`)
- `tests/test_modularization.py` (updated expected logger name from `agent.runner` to `agent.graph.nodes`)
- `docs/implementation-log.md`

### Verification

- `langgraph==1.2.25` was already present in `.venv`; no new package installation or upgrades performed.
- All 40 unit tests pass (9 new mocked LangGraph tests + 31 existing regression tests).
- `index/` and `index/manifest.json` untouched.
- No Academic Planner, IndoBERT, or MCP implementation.

### Next Milestone (not started)

Proceeded to Milestone 4.1: Generic Academic Planner Foundation.

---

## Milestone 4.1 — Academic Planner Domain Foundation

- **Date:** 2026-12-24
- **Status:** Completed

### Objective

Create the typed domain models, state schema, data contracts, and validation layer for the generic Academic Planner without implementing any KP workflow.

### Files Created / Modified

- `planner/models.py` (`PlanStatus`, `StepStatus`, `ALLOWED_TRANSITIONS`, `StudentContext`, `PlanStep`, `AcademicPlan`)
- `planner/state.py` (`PlannerState` `TypedDict`)
- `planner/schemas.py` (`PlanValidationResult`, `PlanTransitionRequest`)
- `planner/validators.py` (`detect_dependency_cycles`, `validate_dependencies`, `validate_citations`, `validate_transition`, `transition_status`, `validate_plan`)
- `planner/__init__.py` (public exports)
- `tests/test_planner.py` (6 unit tests)
- `docs/implementation-log.md`

### Verification

- `agent/`, `ui/`, `tany/`, `index/`, and `index/manifest.json` were untouched.
- No KP workflow implemented yet.

### Next Milestone (not started)

Proceeded to Milestone 4.2 — Student Information Gathering Foundation.

---

## Milestone 4.2 — Student Information Gathering Foundation

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/student-information-gathering.md`

### Files Created / Modified

- `planner/gathering.py` (`FieldSpec`, `GatheringResult`, `gather_information`)
- `planner/kp_context.py` (`KP_FIELD_SPECS`, `gather_kp_context`)
- `planner/__init__.py` (exports)
- `tests/test_gathering.py` (6 unit tests)
- `docs/student-information-gathering.md`
- `docs/implementation-log.md`

### Verification

- `agent/`, `ui/`, `tany/`, `index/`, and `index/manifest.json` untouched.
- No KP eligibility rules, readiness assessment, or plan generation implemented.

### Next Milestone (not started)

Proceeded to Milestone 4.3 — Conversational Information Extraction & Planner Integration.

---

## Milestone 4.3 — Conversational Information Extraction & Planner Integration

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/conversational-information-extraction.md`

### Files Created / Modified

- `planner/extractor.py` (`KPExtractionPayload`, `is_kp_planner_activation`, `extract_kp_fields`)
- `planner/__init__.py` (exports)
- `agent/graph/state.py` (`planner_state`, `planner_active`)
- `agent/graph/nodes.py` (`route_after_initialize`, `planner_gathering`)
- `agent/graph/workflow.py` (conditional route from `initialize`, `planner_state` input/output)
- `agent/runner.py`, `app.py`, `ui/chat.py` (pass-through & Streamlit `st.session_state["planner_state"]`)
- `tests/test_conversational_extraction.py`
- `docs/conversational-information-extraction.md`
- `docs/implementation-log.md`

### Verification

- `index/` and `index/manifest.json` untouched.
- No readiness assessment, KP eligibility rules, or plan generation implemented.

### Next Milestone (not started)

Proceeded to Milestone 4.4 — Generic Workflow Architecture & Workflow Registry.

---

## Milestone 4.4 — Generic Workflow Architecture & Workflow Registry

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/generic-workflow-architecture.md`

### Files Created / Modified

- `planner/workflows/base.py`, `planner/workflows/registry.py`, `planner/workflows/kp.py`, `planner/workflows/__init__.py`
- `agent/graph/nodes.py` (decoupled from direct KP extractor/context imports; dispatches via `DEFAULT_REGISTRY`)
- `tests/test_workflow_registry.py`
- `docs/generic-workflow-architecture.md`
- `docs/implementation-log.md`

### Verification

- Only `kp` is registered; unimplemented topics (`krs`, `cuti`, `skripsi`) and ambiguous requests never route to KP.
- `index/` and `index/manifest.json` untouched.

### Next Milestone (not started)

Awaiting instruction before proceeding.

---

## Milestone 3.5 — LangGraph Final Verification (Verification Only)

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/langgraph-verification.md`

### Objective

Verify full regression suite and LangGraph orchestrator together after the latest `bound_model` caching fix, including mocked graph scenarios and limited live integration.

### Files Created

- `docs/langgraph-verification.md`

### Files Modified

- `docs/implementation-log.md` (this entry only)

No source code, model configuration, index JSON/NPY, or manifest files were modified. No Academic Planner, IndoBERT, or MCP work was performed.

### Verification Results

- Full regression: `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **40 tests, 0 failures, 0 errors (19.707 s)**.
- Fresh mocked LangGraph tests: `.venv\Scripts\python.exe -m unittest tests.test_langgraph -v` → **9 tests, 0 failures (0.668 s)**.
- Live integration (user-approved, existing Gemini config):
  - Q1 normal academic: PASS, 4.710 s, `agent`, 1 tool call, citations valid.
  - Q2 retrieval + citation: PASS, 15.592 s, `agent`, timing logs produced, all 5 citations valid.
  - Q3 multi-tool: PASS, 9.367 s, `agent`, 2 tool calls (`daftar_dokumen`, `baca_halaman`), citation valid.
  - Q4 follow-up: context preserved, 2.212 s, `agent`; **partial citation** — answer contains `[1]` but empty source list because no tool call was made.
- Integrity: `git diff --name-only -- index` empty; manifest check OK; 34 docs / 784 chunks / 3072 dims validated; requirements only expected `langgraph==1.2.25`; model config and UI unchanged.

### Outcome

**PARTIAL** — all automated/mocked/integrity checks pass; live follow-up history-only answer has an unresolved dangling `[1]` citation. Known issue documented; no fix applied under verification-only rules.

### Next Milestone (not started)

Awaiting instruction before Academic Planner implementation.

---

## Milestone 3.6 — Citation Integrity & Conversation Continuity

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/citation-integrity.md`

### Objective

Fix the citation integrity gap found in Milestone 3.5: dangling citation markers on history-only follow-ups and duplicate document/page citations.

### Files Created

- `tests/test_citation_integrity.py` (14 tests)
- `docs/citation-integrity.md`

### Files Modified

- `tany/citations.py` (source identity, historical citation validation/parsing, reconciliation with dedup + renumbering + provenance)
- `agent/graph/nodes.py` (finalization uses `reconcile_agent_citations`)
- `agent/graph/state.py` (optional `citation_provenance` state field)
- `ui/chat.py` (stores structured `"sumber"` metadata on assistant history messages; layout unchanged)
- `docs/implementation-log.md` (this entry only)

No model/embedding/retrieval/top-k/tool-schema changes; index JSON/NPY and manifest untouched; no new dependencies; no Academic Planner/IndoBERT/MCP work.

### Root Cause Summary

- History footer was stripped before sending to the model, and finalization mapped citations only against the current turn's `sesi.terpakai`; history-only follow-ups therefore emitted `[1]` with an empty source list.
- Raw retrieved chunks were never deduplicated by document/page identity, causing repeated source rows and multiple numbers for the same page.

### Verification

- `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **54 tests, 0 failures, 0 errors (29.524 s, exit 0)**.
- New citation tests cover normal citations, history-only reuse, missing/invalid history, duplicate pages, same-doc different pages, multi-doc dedup, renumbering, malformed markers, empty sources, multi-turn continuity, provenance, and non-blind history copying.
- `git diff --name-only -- index` empty; `index/manifest.json` unchanged.

### Outcome

**PASS** — all citation markers resolve to validated unique sources; history-only follow-ups either reuse validated historical sources or strip unsupported markers; duplicate page citations are consolidated and renumbered.

### Next Milestone (not started)

Awaiting instruction before Academic Planner implementation.

---

## Milestone 4.3.1 — Planner & RAG Integration Hardening

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/planner-rag-integration-hardening.md`

### Objective

Harden planner/RAG switching, planner resume/cancellation, state preservation/recovery, and verify live Gemini extraction before Milestone 4.4.

### Files Created

- `planner/intent.py` (deterministic KP activation/resume/cancel/question helpers)
- `tests/test_planner_rag_routing.py` (12 mocked tests)
- `docs/planner-rag-integration-hardening.md`

### Files Modified

- `planner/extractor.py` (moved activation matching to `planner/intent.py`; re-export preserved)
- `planner/__init__.py` (exports new intent helpers)
- `agent/graph/nodes.py` (conservative routing; safe cancel/resume/duplicate-activation controls; valid-only unresolved clearing)
- `agent/graph/state.py` (routing `intent` field)
- `docs/implementation-log.md` (this entry only)

No changes to `index/`, `index/manifest.json`, models, retrieval top-k, tool schemas, UI layout, `requirements.txt`, or persistence layer. No new academic workflows, eligibility rules, readiness assessment, task/timeline generation, generic workflow registry, IndoBERT, MCP, or multi-agent architecture.

### Verification

- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **88 tests, 88 passed, 0 failed, 0 skipped (6.789 s, exit 0)**.
- Live Gemini extraction smoke test (existing config, 5 prompts, no secrets printed):
  - Prompt 1 extracted program/semester/SKS and validated complete.
  - Prompt 2 relative date (`sekitar Februari 2027`) stayed unresolved; no fabricated exact date.
  - Prompt 3 invalid SKS `2000` recorded in `invalid_fields`; prior `110` preserved.
  - Prompt 4 correction `115` updated validated value to `ready_for_analysis`.
  - Prompt 5 ambiguous timing stayed unresolved; no invented fields; one slow call (236 s) but no error.
- `git diff --name-only -- index` empty; manifest check `Manifest up to date (34 documents)`.

### Outcome

**PASS** — active planner can switch to RAG while preserving state; resume/cancel work explicitly and non-destructively; duplicate activation cannot overwrite; live extraction verified; all automated tests pass.

### Next Milestone (not started)

Awaiting instruction before Milestone 4.4.

---

## Milestone 4.5 — Official KP Requirements Mapping

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/kp-official-requirements.md`

### Objective

Extract, structure, and validate official Kerja Praktik requirements from the existing indexed knowledge base with document/page provenance, without inventing rules or implementing readiness assessment.

### Files Created

- `planner/requirements.py` — workflow-independent requirement model, status/type/classification enums, provenance validation against `Gudang`
- `planner/workflows/kp_requirements.py` — verified KP requirements (17), supporting information (3), unverified/conflicting candidates (5), retrieval functions
- `tests/test_kp_requirements.py` — 15 tests
- `docs/kp-official-requirements.md`

### Files Modified

- `planner/__init__.py` — exports generic requirement model/validator
- `planner/workflows/__init__.py` — re-exports KP requirement retrieval interface
- `docs/implementation-log.md` — this entry only

### Source Findings

- Official sources used: D001, D017, D021, D026, D034 (with D034 corroborating D017).
- Verified requirements: 17 (14 mandatory, 2 conditional, 1 optional).
- Supporting procedural information: 3 (monitoring every 2 weeks, institution evaluation output, seminar schedule service timeline).
- Unverified candidates: minimum SKS, minimum semester (regular KP), minimum GPA, prerequisite courses — no official evidence in indexed corpus.
- Conflicting candidate: MBKM Magang/Praktik Kerja minimum semester — D028 hlm. 24 says semester 5 vs D023 hlm. 2 says minimal semester 7; not regular KP and not resolved by assumption.
- No `outdated` records established.

### Verification

- New tests: `tests.test_kp_requirements` → **15 tests, all pass**.
- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **109 tests, 109 passed, 0 failed, 0 skipped (6.992 s, exit 0)**.
- `git diff --name-only -- index` empty; manifest check `Manifest up to date (34 documents)`.
- No index/manifest/source document modification, no embedding regeneration, no new workflow/LLM agent/database/UI changes, no readiness assessment or plan generation.

### Outcome

**PASS** — official KP requirements are structurally represented with verifiable provenance; unverified/conflicting/candidate data is separated from mandatory policy; generic models remain KP-independent.

### Next Milestone (not started)

Awaiting instruction before Milestone 4.6.

---

## Milestone 4.6 — Generic Readiness Assessment Engine

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/generic-readiness-assessment.md`

### Objective

Build a reusable, deterministic readiness assessment engine that evaluates student context against workflow requirements without KP-specific logic, LLM decisions, or conversational integration.

### Files Created

- `planner/assessment.py` — generic assessment models, deterministic rule evaluators, readiness calculation
- `tests/test_readiness_assessment.py` — 27 tests using synthetic workflows/contexts
- `docs/generic-readiness-assessment.md`

### Files Modified

- `planner/models.py` — extended `ReadinessStatus` with `needs_information`, `requires_manual_verification`, `indeterminate` (legacy `unknown` preserved)
- `planner/__init__.py` — exports assessment API
- `docs/implementation-log.md` — this entry only

### Architecture Decisions

- Reused `Requirement`, `RequirementClassification`, `VerificationStatus`, `StudentContext`, and `ReadinessStatus`.
- `planner/assessment.py` imports only `planner.models` and `planner.requirements`; no workflow/KP imports or KP fields.
- Declarative `EvaluationRule` kinds: `boolean`, `numeric_threshold`, `enum_value`, `present`, `manual`. No `eval()`, arbitrary expressions, or LLM decisions.
- `RequirementRule` binds a rule to a requirement and optionally supplies a condition rule for `conditional` requirements.
- Requirement outcomes: `met`, `not_met`, `unknown`, `not_applicable`; each result preserves classification, verification status, evidence, source provenance, missing info, and manual flag.
- Overall calculation precedence: `indeterminate` (no authoritative required items) → `not_ready` (confirmed unmet) → `needs_information` → `requires_manual_verification` → `ready`.
- Non-verified requirements are not evaluated against context and never become satisfied; their rules are ignored with explicit explanation.
- Optional requirements never block; conditional requirements only count as required when their condition evaluates `met`; unknown condition prevents readiness.
- Manual rules return `unknown` with `manual_verification_required=True` and can drive `requires_manual_verification`.
- No KP assessment integration, eligibility rules, task/timeline generation, new workflows, or automatic student-info extraction.

### Verification

- New tests: `tests.test_readiness_assessment` → **27 tests, all pass**.
- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **136 tests, 136 passed, 0 failed, 0 skipped (8.116 s, exit 0)**.
- `git diff --name-only -- index` empty; manifest check `Manifest up to date (34 documents)`.
- No index/manifest/source document modification, no embedding regeneration, no UI/database/workflow/agent changes.

### Outcome

**PASS** — generic deterministic readiness engine works with arbitrary workflow IDs and synthetic requirements, preserves provenance, handles unknown/unverified/conflicting/manual cases conservatively, and remains fully decoupled from KP domain data.

### Next Milestone (not started)

Awaiting instruction before Milestone 4.7.

---

## Milestone 4.7 — KP Readiness Assessment Integration

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/kp-readiness-assessment.md`

### Objective

Integrate the existing verified KP requirement dataset with the generic deterministic assessment engine through a KP-specific adapter with an explicit policy-coverage safeguard and MBKM boundary.

### Files Created

- `planner/workflows/kp_assessment.py` — KP adapter, conservative rule mapping, policy gap retrieval, policy-coverage safeguard, `KPAssessmentResult`
- `tests/test_kp_readiness_assessment.py` — 18 integration/regression tests
- `docs/kp-readiness-assessment.md`

### Files Modified

- `planner/workflows/__init__.py` — re-exports KP assessment API
- `docs/implementation-log.md` — this entry only

### Mapping and Safeguard

- All 17 verified KP requirements mapped to explicit rules: 1 numeric threshold and 16 manual verification.
- `kp_max_duration_three_months` uses `target_duration <= 3` (numeric values treated as months; non-numeric remains unknown).
- All procedural/document/deadline requirements use manual verification because existing KP context has no verified completion evidence.
- Both conditional requirements use explicit manual applicability conditions.
- Optional certificate is manual/optional and never blocks.
- Four unverified regular-KP policy gaps remain separate: minimum SKS, minimum semester, minimum GPA/IPK, prerequisite courses. No thresholds inferred.
- Policy safeguard: generic `ready` becomes `indeterminate` while any policy gap remains; generic `not_ready` from confirmed unmet verified requirement remains `not_ready`; student-information/manual statuses remain distinct.
- MBKM Magang/Praktik Kerja semester conflict is excluded from regular KP rules, policy gaps, and `current_semester` evaluation; `mbkm_scope_note` records the boundary.
- Generic engine `planner/assessment.py` was not modified.

### Verification

- New tests: `tests.test_kp_readiness_assessment` → **18 tests, all pass**.
- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **154 tests, 154 passed, 0 failed, 0 skipped (8.019 s, exit 0)**.
- `git diff --name-only -- index` empty; manifest check `Manifest up to date (34 documents)`.
- No index/manifest/source document modification, embedding regeneration, dependency change, UI/database/agent change, or live Gemini verification.

### Outcome

**PASS** — KP adapter calls the generic engine using actual verified KP requirements, preserves evidence/provenance, prevents false `ready` while official regular-KP policy gaps remain unresolved, keeps MBKM rules isolated, and leaves the generic engine workflow-independent.

### Next Milestone (not started)

Awaiting instruction before Milestone 4.8.

---

## Milestone 4.8 — Generic Academic Action Plan Engine

- **Date:** 2026-12-24
- **Status:** Completed
- **Reference:** `docs/generic-action-plan.md`

### Objective

Build a workflow-independent deterministic engine that converts an existing readiness assessment result into a validated `AcademicPlan` using only explicit caller-supplied task definitions.

### Files Created

- `planner/action_plan.py` — `TaskDefinition`, `TaskTrigger`, deterministic trigger matching, plan generation, existing-validator integration
- `tests/test_action_plan.py` — 29 synthetic tests
- `docs/generic-action-plan.md`

### Files Modified

- `planner/models.py` — minimal compatible extensions: `TaskKind`, `PlanTask.requirement_ids`, `PlanTask.task_kind`, `PlanTask.manual_verification_required`, `PlanTask.optional`, `AcademicPlan.workflow_id`, `AcademicPlan.assessment_status`
- `planner/__init__.py` — re-exports action plan API and `TaskKind`
- `docs/implementation-log.md` — this entry only

### Architecture and Mapping

- `generate_action_plan(workflow, assessment, task_definitions=None, *, student_context=None, plan_id=None, title=None, goal=None, plan_type=...) -> AcademicPlan`.
- Accepts workflow ID string or workflow definition; rejects assessment/workflow mismatch.
- Explicit triggers map `not_ready`, `needs_information`, `requires_manual_verification`, `indeterminate`, `ready`, and requirement statuses `not_met`/unknown manual/non-manual to fixed task definitions.
- Unverified/conflicting/outdated requirement evaluations never trigger actions; not-applicable results never generate tasks; optional requirements require explicit `optional=True` definitions.
- Preserves priorities, requirement associations, dependencies, task kind, optional/manual flags, explicit due dates, and student context copy.
- No deadlines are calculated or invented; plans remain valid with `due_date=None`.
- Generated plans use `PlanStatus.PLAN_GENERATED`; `assessment_status` preserves readiness separately; task completion does not alter verification or readiness.
- Dependency validation rejects duplicates, missing references, self-dependencies, cycles, and invalid date ordering via existing validators; every returned plan passes `validate_plan`.
- Generic engine contains no KP-specific imports/data and does not modify the KP adapter or assessment engine.
- No new lifecycle states were added; older plan data without new optional fields still loads.

### Verification

- New tests: `tests.test_action_plan` → **29 tests, all pass**.
- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **183 tests, 183 passed, 0 failed, 0 skipped (7.094 s, exit 0)**.
- `git diff --name-only -- index` empty; manifest check `Manifest up to date (34 documents)`.
- No index/manifest/source document modification, embedding regeneration, dependency change, UI/database/agent change, or live Gemini verification.

### Outcome

**PASS** — generic deterministic action plan engine generates validated, deadline-conservative plans from explicit task definitions for arbitrary workflows while preserving readiness status, priorities, dependencies, and verification semantics.

### Next Milestone (not started)

Awaiting instruction before Milestone 4.9.
