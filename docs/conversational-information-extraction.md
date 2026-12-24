# Tany.AI — Conversational Information Extraction & Planner Integration (Milestone 4.3)

## Architecture

A single LangGraph `StateGraph` handles both normal RAG chat and explicit KP information gathering:

```text
START -> initialize -> route_after_initialize
                          ├── "planner_gathering" -> planner_gathering -> END
                          └── "agent"             -> {tools -> agent | finalization | fallback}
```

- **Explicit activation only:** `is_kp_planner_activation()` triggers gathering only for explicit planning requests (e.g., `"Bantu saya mempersiapkan KP."`). Normal academic questions (e.g., `"Apa syarat pendaftaran KP?"`) continue through the existing RAG agent.
- **No second orchestrator, no database:** `planner_state` is a plain JSON-serializable `dict` persisted in Streamlit `st.session_state["planner_state"]`.

## Conservative Extraction (`planner/extractor.py`)

- Reuses the existing Gemini `llm_factory` with `with_structured_output(KPExtractionPayload)`.
- Extracts **only** values explicitly provided by the user.
- Non-exact/relative expressions (e.g., `"sekitar Februari 2027"`) are placed in `unresolved_expressions` instead of fabricating an exact date.
- Assistant messages are never passed to the extractor.
- All extracted values pass through Milestone 4.2 `gather_kp_context()` / `FieldSpec` validators; invalid updates are recorded in `invalid_fields` without overwriting prior valid values.
- On extraction error, returns `({}, {})` and logs `kp_extraction_failed`.

## Files Created / Modified

- Created: `planner/extractor.py`, `tests/test_conversational_extraction.py`, `docs/conversational-information-extraction.md`
- Modified: `planner/__init__.py`, `agent/graph/state.py`, `agent/graph/nodes.py`, `agent/graph/workflow.py`, `agent/runner.py`, `app.py`, `ui/chat.py`, `docs/implementation-log.md`

## Known Limitations

- No KP eligibility rules, readiness assessment, or task/timeline generation yet.
- Free-form switching *out* of an active gathering session to an unrelated RAG question requires completing gathering first (or a future intent router / cancel command).
- Live Gemini extraction quality should be verified with a manual smoke test.
