# Tany.AI — Student Information Gathering Foundation (Milestone 4.2)

## Generic Gathering Architecture (`planner/gathering.py`)

- `FieldSpec`: describes a candidate field (`name`, `description`, `question`, `required`, `verified_requirement`, optional `validator`).
- `GatheringResult`: returns `status` (`collecting_information` | `ready_for_analysis`), `collected`, `missing_required`, `unknown_optional`, `invalid_fields`, `questions`, `is_complete`.
- `gather_information(goal, specs, new_answers=None, existing_context=None)`: merges validated partial answers without mutating or losing previous values, ignores ambiguous tokens (`""`, `"?"`, `"belum tahu"`, `"tidak tahu"`, `"entah"`, `"n/a"`), validates types/ranges, and asks focused questions only for missing or invalid required fields.

## KP Context Schema (`planner/kp_context.py`)

All fields are **candidate context fields** (`verified_requirement=False`), NOT verified official KP requirements:
- Required candidate fields for gathering completeness: `program_study`, `current_semester` (1–16), `completed_sks` (0–200).
- Optional candidate fields: `gpa` (0.0–4.0), `prerequisite_courses`, `target_start_date` (`YYYY-MM-DD`), `target_duration`, `internship_location`, `prospective_company`.

## Multi-Turn State & LangGraph Integration

`gather_kp_context(...)` accepts and returns JSON-serializable `dict` data via `GatheringResult.collected`, so callers (including Streamlit `st.session_state` or a future LangGraph node) can persist and resume across turns without adding SQLite or a second orchestrator. The existing `agent/graph/` chatbot flow is unchanged.

## Known Limitations

- No KP eligibility rules, readiness assessment, or action plan generation yet.
- No LLM extraction from free-form text yet; callers pass structured `new_answers`.
- No UI changes.
