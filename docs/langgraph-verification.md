# Tany.AI — Milestone 3.5: LangGraph Final Verification

- **Date:** 2026-12-24
- **Scope:** Verification-only milestone after LangGraph orchestrator foundation and the `bound_model` caching fix.
- **Rules honored:** No architecture refactor, no node logic changes, no index JSON/NPY or manifest modifications, no embedding regeneration, no model/top-k/tool-schema changes, no Academic Planner/IndoBERT/MCP work, no secret exposure. Only this report and `docs/implementation-log.md` were written.

---

## 1. Full Regression Suite (Test 1)

Command run after latest changes:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Result: 40 tests ran, 0 failures, 0 errors — OK (exit 0), 19.707 s.**

Coverage includes:
- Baseline/index/manifest tests (`test_index.py`, `test_behavior.py`, `test_app_baseline.py`)
- Modularization tests (`test_modularization.py`)
- LangGraph orchestrator tests (`test_langgraph.py`)

Index/manifest integrity inside the suite: 34 JSON/NPY pairs, 784 chunks, 3072 dims, all rows normalized; manifest 34/34 entries; exact page lookup; slug mismatch handling.
Tool schemas and interfaces: `cari_dokumen`, `daftar_dokumen`, `baca_halaman` names and expected signatures preserved; `jawab`/`jawab_sederhana` backward-compatible keys verified.

---

## 2. Graph Execution Tests — Mocked APIs (Test 2)

Freshly executed after latest changes:

```powershell
.venv\Scripts\python.exe -m unittest tests.test_langgraph -v
```

**Result: 9 tests ran, 0 failures — OK (exit 0), 0.668 s.**

| Scenario | Test | Result |
|---|---|---|
| Normal response without tools | `test_normal_response_without_tools` | PASS — no tool call, `execution_mode=agent` |
| Single tool call | `test_single_tool_call_and_citation_preservation` | PASS — `cari_dokumen` executed, citation `[1]` preserved |
| Multiple sequential tool calls | `test_multiple_sequential_tool_calls` | PASS — `daftar_dokumen` then `baca_halaman`, 2 tool results, citation mapped |
| Tool execution failure | `test_tool_failure_handled_safely` | PASS — internal error logged, secret not leaked, safe message to LLM |
| Gemini failure → fallback | `test_gemini_failure_routes_to_fallback` | PASS — `execution_mode=fallback`, fallback answer returned |
| Empty model response → fallback | `test_empty_model_response_routes_to_fallback` | PASS — `execution_mode=fallback` |
| Maximum iteration limit | `test_max_iteration_limit_stops_loop` | PASS — stops at `maks_langkah`, forced final answer, tool count capped |
| Conversation history preservation | `test_conversation_history_preserved` | PASS — prior user/assistant messages present, footer stripped |
| Graph compilation | `test_graph_compiles` | PASS |

`bound_model` is created lazily inside each `make_nodes`/graph instance, so mocks per turn receive the expected sequence; existing tests passed against the current implementation.

---

## 3. Live Integration Results (Test 3)

User explicitly approved limited live API calls before requests were sent. Existing Gemini configuration used (`gemini-3.1-flash-lite`, embedding `models/gemini-embedding-001`).

Note: an initial combined batch run was terminated by the harness (`Shell.NotFoundError`) without producing output. It was rerun as four separate calls; only the completed rerun results are reported below.

### 3.1 Normal academic question

- Question: `Apa itu cuti kuliah?`
- Result: **PASS**
- Latency: **4.710 s**
- `execution_mode`: **agent**
- Tools: `cari_dokumen("apa itu cuti kuliah")` (1 call)
- Sources: 5 returned, all valid (`D033 hlm. 43`, `D034 hlm. 12`, `D009 hlm. 2`), with duplicate page citations noted below
- Answer: correctly defined cuti kuliah, types, study-period rule, UKT obligation, requirements, and procedure
- Errors/warnings: none

### 3.2 Retrieval + citation question

- Question: `Bagaimana prosedur pengajuan cuti kuliah?`
- Result: **PASS**
- Latency: **15.592 s**
- `execution_mode`: **agent**
- Tools: `cari_dokumen("prosedur pengajuan cuti kuliah")` (1 call)
- Sources: 5 returned — `[1] D009 hlm. 2`, `[2] D034 hlm. 12`, `[3] D009 hlm. 2`, `[4] D033 hlm. 43`, `[5] D033 hlm. 43`
- Citation verification: all 5 entries resolve to existing manifest documents and existing pages/chunks in the index
- Answer: structured procedure consistent with retrieved documents
- Timing logs produced:

| Log event | Detail |
|---|---|
| `graph_initialize` | 0.14 ms |
| `graph_llm_invoke` | iteration 1 — 2744.31 ms |
| `graph_tools_execute` | 1 tool — 1390.05 ms |
| `graph_llm_invoke` | iteration 2 — 11380.73 ms |
| `graph_finalization` | 0.24 ms, `execution_mode=agent`, total 15526.06 ms |

### 3.3 Multi-tool question

- Question: `Sebutkan daftar dokumen yang tersedia, lalu bacakan isi halaman 1 dari dokumen D021.`
- Result: **PASS**
- Latency: **9.367 s**
- `execution_mode`: **agent**
- Tools (2, same turn): `daftar_dokumen()`, `baca_halaman("D021", 1)`
- Sources: `[1] D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur hlm. 1` — valid
- Answer: listed all available documents and read D021 page 1 content
- Timing logs produced:

| Log event | Detail |
|---|---|
| `graph_initialize` | 0.14 ms |
| `graph_llm_invoke` | iteration 1 — 5556.27 ms |
| `graph_tools_execute` | 2 tools — 1.49 ms |
| `graph_llm_invoke` | iteration 2 — 3760.88 ms |
| `graph_finalization` | 0.17 ms, `execution_mode=agent`, total 9323.89 ms |

### 3.4 Follow-up context question

- Prior history: 2 messages (user: procedure cuti question; assistant: procedure answer about cuti)
- Question: `Berapa lama maksimal cuti kuliah tersebut?`
- Result: **PASS for context continuity; PARTIAL for citation mapping**
- Latency: **2.212 s**
- `execution_mode`: **agent**
- Tools: none (model answered directly from conversation history)
- Sources returned: `[]`
- Answer: `Berdasarkan dokumen yang ada, cuti kuliah yang direncanakan dapat diberikan maksimal selama dua semester selama masa studi [1].`
- Conversation continuity: **verified** — the model correctly resolved “cuti kuliah tersebut” from prior turn and gave the correct 2-semester limit.
- Citation issue: the answer contains `[1]` but the source list is empty because no tool was invoked in this turn and `sesi.terpakai` was empty. The dangling `[1]` could not be resolved to a manifest page.
- Timing logs produced:

| Log event | Detail |
|---|---|
| `graph_initialize` | 1.24 ms |
| `graph_llm_invoke` | iteration 1 — 2140.4 ms |
| `graph_finalization` | 0.31 ms, `execution_mode=agent`, total 2146.67 ms |

### 3.5 Fallback / error masking check

- All four live calls reported `execution_mode=agent`; no fallback was invoked.
- No `agent_failed_using_fallback`, `tool_execution_failed`, or fallback warning events occurred.
- Structured timing logs were emitted for the graph path; fallback was not silently masking any live error.
- (Q1 timing log collection was not attached by the harness for that single call; latency was measured directly, and timing log capture was verified on Q2–Q4.)

---

## 4. Conversation Continuity & Citation Verification

| Check | Result |
|---|---|
| Graph executes normal/retrieval/multi-tool/follow-up turns | PASS (4/4) |
| `execution_mode` reported and correct | PASS — all `agent` |
| Fallback silent masking | NOT OBSERVED — no fallback triggered, no error logs |
| Citations resolve to manifest docs/pages | PASS for Q1–Q3 (all source entries valid) |
| Follow-up context preservation | PASS — model resolved referent from supplied 2-message history |
| Follow-up citation resolution | **PARTIAL** — answer contains `[1]` with empty `sumber` because no tool was called |

Duplicate source rows remain visible for repeated pages (known audit B7):
- Q1: `[1]` and `[2]` both `D033 hlm. 43`; `[4]` and `[5]` both `D009 hlm. 2`
- Q2: `[1]` and `[3]` both `D009 hlm. 2`; `[4]` and `[5]` both `D033 hlm. 43`
All resolve to valid pages; this is a presentation/citation-dedup limitation, not an invalid document mapping.

---

## 5. Timing Measurements

| Check | Latency |
|---|---:|
| Full regression suite (40 tests) | 19.707 s |
| LangGraph mocked tests (9 tests) | 0.668 s |
| Live Q1 normal academic | 4.710 s |
| Live Q2 retrieval + citation | 15.592 s |
| Live Q3 multi-tool | 9.367 s |
| Live Q4 follow-up | 2.212 s |

Graph timing logs (`duration_ms`, `total_ms`, `iteration`, `tool_count`, `execution_mode`) were produced for Q2, Q3, and Q4 as listed above. Live latency was much lower in this run than the earlier 68.7 s smoke test, but still variable.

---

## 6. Integrity Check (Test 4)

| Check | Result |
|---|---|
| `git diff --name-only -- index` | **empty** |
| `index/manifest.json` unchanged | **confirmed** — `scripts/build_manifest.py --check` reports manifest up to date; `scripts/validate_index.py` OK (34 docs, 784 chunks, 3072 dims, 34 manifest entries) |
| `requirements.txt` changes | Only expected `langgraph==1.2.25` added in Milestone 3; no unexpected dependency changes |
| Model configuration unchanged | `MODEL = "gemini-3.1-flash-lite"`, `MAKS_LANGKAH = 4`, `DEFAULT_EMBED_MODEL = "models/gemini-embedding-001"` |
| UI unchanged | `ui/chat.py` / `ui/styles.py` structure preserved; `app.py` remains thin entry point |
| Planner/IndoBERT/MCP | Not implemented; `planner/__init__.py` remains placeholder only |

---

## 7. Known Issues / Recommendations

1. **Follow-up dangling citation:** when a follow-up is answered from conversation history without a tool call, `[1]` may appear while `sumber` is empty. Consider (in a future milestone) either forcing retrieval for factual follow-ups when citations are present, or stripping/remapping inherited citation markers. Not fixed here per verification-only rule.
2. **Duplicate source rows (B7):** multiple citation numbers can map to the same page; still valid but redundant.
3. **Variable live latency:** 2–16 s in this run, previously ~69 s; no timeout/retry policy exists for chat LLM calls.
4. **Q1 timing log capture gap:** harness did not attach the capture handler to that subprocess; application still emits graph timing logs (verified on Q2–Q4).
5. **Harness termination:** the first combined live batch was killed by the harness (`Shell.NotFoundError`); rerun individually succeeded.
6. Existing deferred debt unchanged: embedding 20 s retry sleep, `bersihkan()` marker edge case, module-global `_pakai_task_type`, fixed top-5 retrieval, stale README/notebook/`arsip/`, missing `uji_prompt_v1.csv`, unpinned dependencies, PDF extraction quality.

---

## 8. Final Assessment

**PARTIAL**

- **PASS:** Full regression suite (40/40), fresh mocked LangGraph suite (9/9), live graph execution on normal academic, retrieval+citation, and multi-tool questions; execution_mode reporting; no fallback masking; timing logs; conversation continuity; index/manifest/requirements/UI/model integrity.
- **Gap:** the live follow-up turn produced a citation marker `[1]` without a resolved source because the model skipped tool calling and answered from history. This is a reproducible citation-integrity limitation for history-only answers, not a LangGraph execution failure.

No source changes were made during this verification milestone. Awaiting instructions before any Academic Planner work.
