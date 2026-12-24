# Tany.AI — Planner & RAG Integration Hardening (Milestone 4.3.1)

- **Date:** 2026-12-24
- **Scope:** Harden planner/RAG switching, resume/cancel lifecycle, state preservation, and live Gemini extraction before Milestone 4.4.
- **No new workflows:** No generic workflow registry/selection engine, KRS/cuti/skripsi workflow, KP eligibility/readiness, task/timeline generation, database, UI redesign, or new dependency was introduced.

---

## 1. Architecture Inspected

Verified directly in code:

- `planner/extractor.py` — explicit KP activation matching and Gemini structured extraction (`KPExtractionPayload`).
- `planner/gathering.py` / `planner/kp_context.py` — generic gathering with `FieldSpec` validators; invalid values never overwrite `collected`.
- `agent/graph/nodes.py` — `initialize` routed either to `planner_gathering` or the existing RAG agent; before this milestone every message while a planner state was active went to `planner_gathering`.
- `agent/graph/workflow.py` — single `StateGraph`; `planner_state` passed in and returned out.
- `agent/runner.py` / `app.py` — pass-through of `planner_state`; no second orchestrator.
- `ui/chat.py` — stores `st.session_state["planner_state"]` separately from `st.session_state["messages"]`; passes it on each turn and saves the returned state after every turn.

---

## 2. Routing Behavior

New deterministic helpers live in `planner/intent.py` (no second LLM):

| Priority | Condition | Intent | Route |
|---|---|---|---|
| 1 | Explicit cancel phrase (not negated, not a question) | `planner_cancel` | `planner_gathering` (control only, no extraction) |
| 2 | Explicit resume phrase (not negated, not a question) | `planner_resume` | `planner_gathering` (control only, no extraction) |
| 3 | Explicit activation phrase (not negated, not a question) | `planner_activation` | `planner_gathering` (blocked safely if already active) |
| 4 | Planner active + message looks like a question (`?` or interrogative opener) | `rag` | existing RAG agent; planner state preserved |
| 5 | Planner active + non-question statement | `planner_answer` | `planner_gathering` (Gemini extraction + validation) |
| 6 | Default (no active planner) | `rag` | existing RAG agent |

Key rules:

- `is_kp_planner_activation()` now rejects negated, interrogative, resume, and cancel phrasing (e.g. `"Bagaimana cara mempersiapkan KP?"` and `"Batalkan persiapan KP."` are not activations).
- `looks_like_question()` detects `?` or starts-with question words (`apa`, `apakah`, `bagaimana`, `berapa`, `kapan`, `mengapa`, `kenapa`, `siapa`, `di mana`, etc.).
- Clear explicit commands (`Batalkan persiapan KP.`, `Lanjutkan persiapan KP saya.`) are matched without calling Gemini.
- Ambiguous messages do not trigger destructive changes: active state is only modified on a valid planner-answer extraction or explicit cancel/resume.

Routing examples:

- Active planner + `"Apa prosedur pengajuan cuti kuliah?"` → `agent` (`execution_mode="agent"`), same `planner_state` returned unchanged.
- Active planner + `"Saya semester 6."` → `planner_gathering`, updates validated fields.
- Active planner + `"Lanjutkan persiapan KP saya."` → `planner_gathering`, no extraction, asks only missing fields.
- Active planner + `"Batalkan persiapan KP."` → `planner_gathering`, `active=False`, `status="cancelled"`, collected data retained.
- Active planner + `"Bantu saya mempersiapkan KP."` → blocked clarification; existing session returned unchanged.

---

## 3. Planner Lifecycle, Resume, and Cancellation

### Normal activation / gathering
- State shape (JSON-serializable dict): `active`, `status`, `collected`, `missing_required`, `unknown_optional`, `invalid_fields`, `unresolved_expressions`, `last_user_statement`.
- Complete gathering sets `active=False`, `status="ready_for_analysis"`.
- Invalid extraction records `invalid_fields` and keeps prior validated `collected` values unchanged.
- `unresolved_expressions` are preserved; an unresolved key is cleared only when a valid value for that key is extracted.

### Resume
- Requires a previously stored `planner_state`.
- Does not call the extraction LLM; recomputes gathering from stored `collected` and asks only missing/unresolved items.
- Works after RAG switching (state still active) and after cancellation (reactivates preserved session).
- If no session exists: clear "belum ada sesi tersimpan" response, no state created.
- If session already complete: reports `ready_for_analysis` and preserves state.

### Cancellation
- Only acts when `active` is truthy.
- Sets `active=False`, `status="cancelled"`; keeps `collected` and other context fields intact.
- Conversation history (`messages`) is not touched.
- If no active session: safe "tidak ada sesi aktif" response; completed/inactive state is left unchanged.
- Explicit cancellation is the only way to start a new KP activation while an existing session is active.

### New activation while active
- Does not call extraction and does not overwrite the session.
- Returns a clarification message instructing the user to cancel first (`Batalkan persiapan KP`) before starting a new session.

---

## 4. State Persistence and Recovery

- `ui/chat.py` already stores `planner_state` separately in Streamlit `st.session_state`; unchanged in this milestone.
- The graph initializes with the prior state; the RAG agent nodes return partial state updates that do not include `planner_state`, so LangGraph retains the prior planner state.
- `workflow.run_graph()` returns `planner_state` on every path (RAG, fallback, planner), so the UI saves the preserved state after each turn.
- Ordinary chat history remains in `st.session_state.messages` and is independent of planner state.
- `GraphState` gained `intent` (routing field); no new persistence layer.

---

## 5. Live Gemini Extraction Smoke Test

Configuration check (no secret printed): `.env` present, `GEMINI_API_KEY` present, model `gemini-3.1-flash-lite`. Live calls were made with the existing `agent.llm.get_llm` factory; 5 extraction calls + local `gather_kp_context` validation sequentially.

| # | Prompt | Latency | Extracted | Unresolved | Validation result |
|---|---|---:|---|---|---|
| 1 | `Saya mahasiswa Teknik Informatika semester 6 dan sudah menyelesaikan 110 SKS.` | 17.424 s | `program_study="Teknik Informatika"`, `current_semester=6`, `completed_sks=110` | `{}` | Complete: `ready_for_analysis`, optional fields only unknown |
| 2 | `Saya ingin mulai KP sekitar Februari 2027.` | 1.070 s | `{}` | `{"target_start_date": "sekitar Februari 2027"}` | No exact date fabricated; collected unchanged |
| 3 | `SKS saya 2000.` | 6.862 s | `{"completed_sks": 2000}` | `{}` | Invalid (`SKS harus di antara 0 sampai 200.`); prior `completed_sks=110` preserved; `invalid_fields` contains `completed_sks` |
| 4 | `Koreksi, SKS saya 115.` | 0.678 s | `{"completed_sks": 115}` | `{}` | Updated to `115`; `invalid_fields={}`; `ready_for_analysis` |
| 5 | `Saya belum yakin kapan mulai KP, mungkin nanti setelah semester depan.` | 236.456 s | `{}` | `{"target_start_date": "setelah semester depan"}` | No fabricated date/fields; collected unchanged |

Notes:
- All 5 calls returned structured `KPExtractionPayload` successfully; no API/auth/quota errors occurred.
- No exact start date was fabricated for relative expressions; both relative date prompts were placed in `unresolved_expressions`.
- Invalid update (`2000`) did not overwrite validated `110`; correction (`115`) updated it.
- Test 5 had an unusually high latency (236 s) with no error; earlier calls were 0.7–17.4 s.
- No API key, token, or secret was printed in output or this report.

---

## 6. Automated Tests

New file `tests/test_planner_rag_routing.py` (12 mocked tests):

- deterministic intent detection (activation/resume/cancel/question)
- active planner → RAG switching with state preserved
- RAG response while planner stays active (no extraction call)
- resume asks only missing fields and preserves validated data
- explicit cancellation preserves collected data and conversation history
- resume after cancellation
- cancel without active session / completed state safe
- new activation while active cannot overwrite
- resume without saved session
- negated cancel and question during active session are non-destructive
- invalid update preserves validated value; correction updates and completes
- resume completed session reports ready without re-extraction

Full suite:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Total: 88 tests — Passed: 88, Failed: 0, Skipped: 0 (OK, exit 0, 6.789 s).**

Existing extraction, gathering, planner, RAG, LangGraph, citation, and index/manifest tests all pass.

---

## 7. Integrity Check

- `git diff --name-only -- index`: empty.
- `scripts/build_manifest.py --check`: `Manifest up to date (34 documents).`
- No embedding regeneration, model/top-k/tool-schema changes.
- `requirements.txt` unchanged in this milestone (only prior expected `langgraph==1.2.25`).
- No UI redesign; `ui/chat.py`, `app.py`, `workflow.py`, `runner.py` untouched in this milestone.
- No new database, workflow, readiness assessment, or multi-agent component.

---

## 8. Remaining Limitations

- Intent detection is deterministic phrase/question-shape based, not semantic. A declarative request without `?` or an interrogative opener while planner is active (e.g. `"Jelaskan prosedur cuti kuliah"`) is treated as a planner answer attempt; extraction returns no fields and state is unchanged, but it does not switch to RAG. Users should phrase academic questions as questions.
- Starting a new KP session while one is active requires explicit cancellation first; there is no multi-step confirmation state.
- Cancellation preserves collected data; resuming reactivates it rather than starting fresh. A deliberate fresh-session reset command is not implemented.
- Resume is only for the single stored KP session (`planner_state`); no multi-session manager or generic workflow state yet.
- Planner state remains an in-memory Streamlit session dict; no cross-session persistence by design.
- Live extraction latency is variable (0.7–236 s observed); no timeout/retry policy beyond existing client behavior.

---

## 9. Conclusion

**PASS** — active planner sessions can switch to RAG without losing KP progress, resume and cancellation are deterministic and safe, new activation cannot overwrite an active session, live Gemini extraction was verified with no secret exposure, all 88 automated tests pass, and index/manifest remain unchanged.
