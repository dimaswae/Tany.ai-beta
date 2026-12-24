# Tany.AI — Generic Academic Action Plan Engine (Milestone 4.8)

- **Date:** 2026-12-24
- **Engine:** `planner/action_plan.py`
- **Compatibility:** reuses `AcademicPlan`, `PlanTask`, `PlanType`, `PlanStatus`, `TaskStatus`, `TaskPriority`, `TaskKind`, `ReadinessStatus`, `StudentContext`, and the existing plan validators.
- **Scope:** Generic deterministic conversion of readiness assessment results into `AcademicPlan` tasks using caller-supplied task definitions.
- **Not in scope:** KP-specific task definitions, conversational/LangGraph integration, Streamlit changes, persistence, MCP/Trello/Calendar, new models/LLM task decisions, invented deadlines, or changes to `index/`.

---

## 1. Architecture

```text
workflow (id string or definition with workflow_id/display_name)
assessment (AssessmentResult)
task_definitions (explicit list[TaskDefinition])
student_context (optional StudentContext or mapping)
        |
        v
generate_action_plan(...)
  |-- resolve workflow ID/display name
  |-- reject assessment workflow mismatch
  |-- index/validate assessment requirement results
  |-- validate task definitions, requirement references, dependencies
  |-- match explicit triggers (requirement and/or assessment status)
  |-- build PlanTask records with pending status
  |-- construct AcademicPlan (PlanStatus.PLAN_GENERATED)
  |-- validate with existing validate_plan(...)
        |
        v
AcademicPlan
```

The engine is workflow-independent: it imports only generic planner models, assessment models, requirement enums, and existing validators. It has no KP/workflow-specific imports, fields, or hardcoded procedures.

---

## 2. Public API

From `planner.action_plan` (also re-exported from `planner`):

- `TaskDefinition` — explicit reusable task template.
- `TaskTrigger` — explicit trigger enum.
- `generate_action_plan(workflow, assessment, task_definitions=None, *, student_context=None, plan_id=None, title=None, goal=None, plan_type=PlanType.ACADEMIC_PROCEDURE) -> AcademicPlan`

Key behavior:

- `workflow` accepts a workflow ID string or any definition object exposing `workflow_id` (and optional `display_name`).
- `assessment` must be an `AssessmentResult`; its `workflow_id` must match the requested workflow ID.
- Task definitions are evaluated only against the supplied assessment result and its requirement evaluations.
- The original assessment, workflow object, student context, and task definitions are not mutated.
- `student_context` mappings are stored as `StudentContext.metadata`; existing `StudentContext` instances are copied with copied metadata.
- Defaults: `plan_id = "<workflow_id>_action_plan"`, `title = "<display_name> Action Plan"`, and a goal describing the assessment status.
- Returned plans always use `PlanStatus.PLAN_GENERATED` and preserve the input `ReadinessStatus` in `AcademicPlan.assessment_status`; existing `readiness` remains unset unless a caller sets it later.

---

## 3. Task Definition Contract

`TaskDefinition` is a frozen Pydantic model with:

| Field | Contract |
|---|---|
| `task_id` | Stable unique identifier for the generated plan. |
| `title` / `description` | Human-readable task text. |
| `priority` | Existing `TaskPriority` (`low`, `medium`, `high`); preserved verbatim. |
| `requirement_ids` | Requirement IDs this task addresses, validated against the assessment results. |
| `triggers` | Non-empty list of explicit `TaskTrigger` values. |
| `dependencies` | Task IDs that must already exist in the definitions; validated before return. |
| `optional` | Whether this definition may target optional requirements (default `False`). |
| `manual_verification_required` | Copied to `PlanTask.manual_verification_required`. |
| `task_kind` | `TaskKind.ACTIONABLE` or `TaskKind.INFORMATIONAL`. |
| `due_date` | Optional explicit date; copied unchanged, otherwise `None`. |

Definitions are declarative data: the engine contains no `eval()`, arbitrary expressions, LLM calls, or hidden academic assumptions.

---

## 4. Assessment-to-Task Mapping

### Trigger model

Requirement triggers (`REQUIREMENT_NOT_MET`, `REQUIREMENT_UNKNOWN`, `REQUIREMENT_MANUAL_VERIFICATION`) require `requirement_ids` and only match when:

- the related requirement evaluation is `verified` (unverified/conflicting/outdated candidates never trigger actions);
- its status is not `not_applicable`;
- optional requirements are skipped unless the definition sets `optional=True`;
- the specific rule matches:
  - `REQUIREMENT_NOT_MET` → evaluation `not_met`;
  - `REQUIREMENT_UNKNOWN` → evaluation `unknown` and no manual verification required;
  - `REQUIREMENT_MANUAL_VERIFICATION` → evaluation `unknown` and manual verification required.

Assessment triggers match the overall `AssessmentResult.overall_status`:

| Trigger | Assessment status |
|---|---|
| `ASSESSMENT_NOT_READY` | `not_ready` |
| `ASSESSMENT_NEEDS_INFORMATION` | `needs_information` |
| `ASSESSMENT_REQUIRES_MANUAL_VERIFICATION` | `requires_manual_verification` |
| `ASSESSMENT_INDETERMINATE` | `indeterminate` |
| `ASSESSMENT_READY` | `ready` |

A definition is emitted once if any trigger matches; multiple matching triggers never duplicate a task. Definitions that reference only optional requirements require `optional=True`; definitions that reference only `not_applicable` results are never emitted.

### Outcome behavior

- **`not_ready`**: requirement-level `not_met` triggers generate remediation tasks; assessment-level `ASSESSMENT_NOT_READY` tasks may be configured too.
- **`needs_information`**: unknown/non-manual requirement triggers and/or `ASSESSMENT_NEEDS_INFORMATION` generate explicit information-gathering tasks. Missing information is never converted into an assumption.
- **`requires_manual_verification`**: manual unknown requirement triggers and/or `ASSESSMENT_REQUIRES_MANUAL_VERIFICATION` generate explicit verification tasks.
- **`indeterminate`**: `ASSESSMENT_INDETERMINATE` generates only explicitly configured uncertainty-resolution/informational tasks. The engine does not invent official policy rules or pretend uncertainty is resolved.
- **`ready`**: only explicitly configured next-step tasks (for example `ASSESSMENT_READY` or matching requirement triggers) are generated; no mandatory requirements or procedures are invented.
- **Optional / `not_applicable`**: no tasks by default; explicit optional definitions can include optional tasks.

---

## 5. Dependency and Lifecycle Handling

- Duplicate `task_id` definitions are rejected.
- Requirement triggers without `requirement_ids` are rejected.
- Unknown requirement ID references are rejected.
- Self-dependencies are rejected explicitly as a dependency cycle.
- Definition dependencies must refer to defined tasks; dependencies missing from the generated plan are rejected by the existing `validate_plan` dependency validator.
- Generated tasks with circular dependencies are rejected by `validate_plan` (which calls `detect_dependency_cycles` / `validate_dependencies`).
- Every returned plan is validated with `validate_plan(plan)`; validation failure raises `ValueError` rather than returning an invalid plan.
- Priorities, requirement associations, dependencies, task kind, optional flag, manual-verification flag, and explicit due dates are copied unchanged.
- Plan lifecycle: generated plans start at `PlanStatus.PLAN_GENERATED`; existing `ALLOWED_TRANSITIONS` and `transition_status` remain unchanged. Generated tasks start `TaskStatus.PENDING`.
- A generated plan is never labeled `ready` merely because tasks exist. `assessment_status` records the input readiness status separately from lifecycle `status`.
- Completing a task (changing task status) does not alter `assessment_status` or requirement verification status.

No new lifecycle states were required; existing models represent the behavior.

---

## 6. Dates and Deadlines

- The engine never computes or invents due dates.
- `PlanTask.due_date` is copied only from an explicit `TaskDefinition.due_date`; otherwise it stays `None`.
- Plans without deadlines are valid.
- Explicit due dates are still checked by existing `validate_plan` (`validate_date_ordering`), which rejects a task due before one of its dependencies.

---

## 7. Examples (Synthetic Workflows)

### Example: `not_ready` remediation

```python
from planner.action_plan import TaskDefinition, TaskTrigger, generate_action_plan
from planner.assessment import AssessmentResult, RequirementEvaluation, RequirementEvaluationStatus
from planner.models import ReadinessStatus

assessment = AssessmentResult(
    workflow_id="thesis",
    overall_status=ReadinessStatus.NOT_READY,
    explanation="Proposal is unmet.",
    requirement_results=[
        RequirementEvaluation(
            requirement_id="proposal",
            title="Proposal",
            classification="mandatory",
            verification_status="verified",
            status=RequirementEvaluationStatus.NOT_MET,
            explanation="Evidence shows the proposal is incomplete.",
        )
    ],
)
plan = generate_action_plan(
    "thesis",
    assessment,
    [
        TaskDefinition(
            task_id="submit_proposal",
            title="Submit revised proposal",
            description="Complete and submit the missing mandatory proposal.",
            requirement_ids=["proposal"],
            triggers=[TaskTrigger.REQUIREMENT_NOT_MET],
        )
    ],
)
# plan.status == PlanStatus.PLAN_GENERATED
# plan.assessment_status == ReadinessStatus.NOT_READY
# plan.tasks[0].status == TaskStatus.PENDING
```

### Example: `indeterminate` official-policy uncertainty

```python
assessment = AssessmentResult(
    workflow_id="exchange",
    overall_status=ReadinessStatus.INDETERMINATE,
    explanation="Official policy gap remains unresolved.",
)
plan = generate_action_plan(
    "exchange",
    assessment,
    [
        TaskDefinition(
            task_id="confirm_policy",
            title="Confirm official policy with the authorized unit",
            description="Verify the unresolved policy before relying on it.",
            triggers=[TaskTrigger.ASSESSMENT_INDETERMINATE],
            task_kind="informational",
        )
    ],
)
```

### Example: `needs_information` with no deadlines

```python
plan = generate_action_plan(
    "scholarship",
    assessment,
    [
        TaskDefinition(
            task_id="provide_transcript",
            title="Provide transcript",
            requirement_ids=["transcript"],
            triggers=[TaskTrigger.REQUIREMENT_UNKNOWN],
        )
    ],
)
assert plan.tasks[0].due_date is None
```

---

## 8. Tests

`tests/test_action_plan.py` contains **29 synthetic tests** covering:

- not-ready remediation, needs-information, manual-verification, indeterminate, ready next steps;
- optional and not-applicable handling;
- priority/requirement association preservation;
- trigger deduplication, unverified non-triggering;
- valid dependencies, missing dependencies, self-dependencies, cycles, duplicate definitions, invalid requirement references;
- no invented deadlines, explicit due date preservation, date-ordering regression;
- lifecycle and task-completion isolation from verification/readiness status;
- empty definitions, multiple workflow IDs, source-level workflow independence;
- no mutation of assessment/workflow/context/definitions;
- backward-compatible loading of older plan data without new fields.

Tests use synthetic workflow IDs and synthetic assessment results. No live Gemini calls, conversational workflows, or KP-specific task definitions were exercised.

### Verification

- New tests: **29 tests, all pass**.
- Full suite: `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **183 tests, 183 passed, 0 failed, 0 skipped, 0 errors (7.094 s, exit 0)**.
- `index/` diff empty; manifest check: `Manifest up to date (34 documents).`
- No dependency changes in this milestone.

---

## 9. Known Limitations

- Task definitions are supplied by the caller; no KP or other academic workflow task catalog exists yet.
- The engine does not import readiness assessment provenance into `AcademicPlan.readiness`; it preserves `assessment_status` and task-level requirement associations only.
- `source_citations` on generated tasks remain empty because `TaskDefinition` has no citation field; no citation integration is attempted.
- Due dates exist only if the caller explicitly provides them in a task definition; workflow data is not parsed for dates.
- Conversational/LangGraph orchestration, Streamlit UI, persistence, and external integrations remain unwired in this milestone.
