# Tany.AI — Academic Planner Foundation (Milestone 4.1)

## Domain Model (`planner/models.py`)

- **`PlanType`**: `personal_academic`, `academic_procedure` (future initial workflow: `kerja_praktik`).
- **`PlanStatus`**: `collecting_information`, `ready_for_analysis`, `analyzing`, `plan_generated`, `needs_revision`, `error`.
- **`AcademicPlan`**: `plan_id`, `plan_type`, `title`, `goal`, `student_context`, `status`, `readiness`, `tasks`, `timeline`, `citations`, `created_at` (with `to_dict()` / `from_dict()`).
- **`PlanTask`**: `task_id`, `title`, `description`, `priority`, `status`, `dependencies`, `due_date`, `source_citations`.
- **`ReadinessAssessment`**: `overall_status`, `fulfilled_requirements`, `unmet_requirements`, `unknown_requirements`, `explanation`, `citations`.
- **`RequirementItem`**: `requirement_id`, `description`, `citations`.
- **`StudentContext`**: `program`, `semester` (1–16), `metadata`.

## Data Contracts & State

- `planner/schemas.py`: `PlanValidationResult`, `PlanTransitionRequest`.
- `planner/state.py`: minimal `PlannerState` `TypedDict` (`plan`, `active_step_id`, `validation_errors`, `status`).

## Planner Lifecycle (`ALLOWED_TRANSITIONS`)

- `collecting_information` → `ready_for_analysis` | `error`
- `ready_for_analysis` → `analyzing` | `collecting_information` | `error`
- `analyzing` → `plan_generated` | `needs_revision` | `error`
- `plan_generated` → `needs_revision` | `error`
- `needs_revision` → `collecting_information` | `ready_for_analysis` | `analyzing` | `error`
- `error` → `collecting_information` | `needs_revision`

## Deterministic Validation Rules (`planner/validators.py`)

No LLM calls are used for validation:
- Duplicate `task_id` detection.
- Unknown dependency target detection.
- Circular dependency detection (DFS).
- Date ordering check (`task.due_date >= dependency.due_date`).
- Readiness consistency (`ready` cannot have unmet/unknown requirements; `not_ready` must have unmet requirements).
- Citation reference validation at plan, readiness, requirement, and task levels against caller-supplied `valid_sources`.
- Controlled lifecycle transitions via `validate_transition()` / `transition_status()`.

## Citation Integration

Planner models store citation reference strings and validate them against known source IDs from the existing `tany/` knowledge/citation layer. No second citation engine is introduced.

## Future LangGraph Integration Boundary

The existing `agent/graph/` flow is unchanged. In a future milestone, a LangGraph node can invoke `planner/` validators and store a `PlannerState` snapshot without duplicating `GraphState` or introducing another orchestrator.

## Known Limitations

- No KP-specific workflow, requirements, or plan generation implemented yet.
- No Gemini integration in `planner/`.
- No UI changes.
