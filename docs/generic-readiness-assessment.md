# Tany.AI — Generic Readiness Assessment Engine (Milestone 4.6)

- **Date:** 2026-12-24
- **Module:** `planner/assessment.py`
- **Scope:** Deterministic, workflow-independent evaluation of student context against workflow requirements.
- **Boundary:** Generic engine only. No KP conversational integration, KP eligibility rules, task/timeline/action-plan generation, LLM decisions, new workflow, database, UI change, embedding regeneration, or index/manifest modification.

---

## 1. Architecture

```text
Workflow (ID or definition)
        +
StudentContext / mapping
        +
Iterable[Requirement]              (from planner/requirements.py)
        +
RequirementRule / EvaluationRule   (deterministic evaluators)
        |
        v
assess_readiness(...)
        |
        v
AssessmentResult
  ├── overall_status
  ├── explanation
  ├── blocking_requirement_ids
  ├── missing_information
  ├── manual_verification_requirement_ids
  └── requirement_results[RequirementEvaluation]
```

Responsibility boundaries:

| Module | Responsibility |
|---|---|
| `planner/requirements.py` | Requirement definitions, classification, verification status, provenance |
| `planner/assessment.py` | Generic deterministic evaluation and readiness calculation |
| `planner/models.py` | `StudentContext`, extended `ReadinessStatus`, existing plan/readiness summary models |
| `planner/workflows/kp_requirements.py` | KP-specific requirement dataset (not imported by the engine) |
| `planner/workflows/kp.py` | KP workflow definition (not imported by the engine) |

`planner/assessment.py` imports only `planner.models` and `planner.requirements`. It has no workflow-domain imports and no KP-specific fields or rules.

---

## 2. Inputs

```python
assess_readiness(
    workflow: str | workflow definition with .workflow_id,
    student_context: StudentContext | Mapping[str, Any],
    requirements: Iterable[Requirement],
    rules: Iterable[RequirementRule] | Mapping[str, EvaluationRule | RequirementRule] | None = None,
) -> AssessmentResult
```

- **Workflow:** a workflow ID string or any object exposing `.workflow_id` (for example a `WorkflowDefinition`). Every requirement must match that workflow ID.
- **Student context:** a flat mapping, or `StudentContext` whose `program`, `semester`, and `metadata` are flattened into context fields. Dotted keys can address nested mappings.
- **Requirements:** existing `Requirement` records. Requirement IDs must be unique and belong to the assessed workflow.
- **Rules:** explicit deterministic rules bound to requirement IDs. Duplicate rules, unknown requirement IDs, and condition rules attached to non-conditional requirements are rejected with `ValueError`.
- Missing rules are not guessed: a required requirement with no rule remains `unknown`.

`ReadinessStatus` now also defines `needs_information`, `requires_manual_verification`, and `indeterminate`; the pre-existing `unknown` value remains for legacy `ReadinessAssessment` data.

---

## 3. Evaluation Contract

### 3.1 Declarative rules

No `eval()`, arbitrary expressions, or LLM decisions are used.

`EvaluationRule` supports:

| Kind | Required fields | Evaluation |
|---|---|---|
| `boolean` | `field`, `expected_bool` | `met` if value is a boolean equal to expected; `not_met` otherwise |
| `numeric_threshold` | `field`, `threshold`; optional `operator` (`at_least`, `at_most`, `greater_than`, `less_than`, `equals`) | Compares numeric value (booleans and non-numbers are not numeric) |
| `enum_value` | `field`, non-empty `allowed_values` | Case-insensitive string membership |
| `present` | `field` | `not_met` for an explicit empty string/collection; `met` for a non-empty value |
| `manual` | non-empty `instructions`; optional `field` for evidence display | Never decides automatically; returns `unknown` with `manual_verification_required=True` |

Absent/`None` fields return `unknown` with the field in `missing_information`. Blank strings and invalid value types also remain `unknown`.

`RequirementRule` binds one `EvaluationRule` to a `requirement_id` and optionally supplies a `condition: EvaluationRule` for a `conditional` requirement.

### 3.2 Requirement-level outcomes

`RequirementEvaluationStatus`:

- `met` — available evidence confirms the requirement is satisfied.
- `not_met` — available evidence confirms the requirement is not satisfied.
- `unknown` — insufficient student information, missing configured rule, non-authoritative requirement, or manual verification required.
- `not_applicable` — a conditional requirement's condition was established as not met.

Every `RequirementEvaluation` contains:

- `requirement_id` and `title`
- `classification` and `verification_status`
- `status` and `explanation`
- `student_evidence`
- `source_references` (evidence source, document ID/title, page, original excerpt when present)
- `missing_information`
- `manual_verification_required`

Source provenance is copied from the requirement even for non-authoritative records, so conflicts and candidate rules remain traceable.

---

## 4. Overall Readiness Calculation

Precedence is deterministic and is not a percentage or a count of passed requirements:

1. **No authoritative mandatory/applicable-conditional requirements** → `indeterminate`.
   - Includes empty input, only optional items, only inapplicable conditionals, or only unverified/conflicting/outdated items.
2. **Any authoritative applicable required requirement `not_met`** → `not_ready`.
3. **Any authoritative applicable required requirement `unknown` with missing/invalid automatic information** → `needs_information`.
4. **Only manual unknowns remaining** → `requires_manual_verification`.
5. **All authoritative applicable required requirements `met`** → `ready`.

Authoritative requirements are verified records classified as `mandatory`, or `conditional` whose condition evaluated `met`. Verified optional requirements never block readiness. A conditional requirement whose condition is `not_met` is `not_applicable` and does not block.

A conditional requirement with no condition evaluator, or whose condition is `unknown`, returns `unknown` and prevents readiness until applicability is established.

### Treatment of unverified and conflicting rules

- `verified` requirements may be evaluated and used for readiness.
- `unverified`, `conflicting`, and `outdated` requirements are not evaluated against student context. Their rules are ignored and they return `unknown` with an explicit explanation.
- They never become satisfied requirements and cannot by themselves make a student ready.

### Manual verification

A `manual` rule returns `unknown` with `manual_verification_required=True`. An authoritative required manual item blocks readiness through `requires_manual_verification`. Optional manual items are reported in `manual_verification_requirement_ids` but do not block.

---

## 5. Examples

### Example A — all mandatory requirements met

```python
reqs = [Requirement(... "form_submitted" ...)]
rules = [RequirementRule(
    requirement_id="form_submitted",
    rule=EvaluationRule(kind=EvaluationKind.BOOLEAN, field="submitted", expected_bool=True),
)]
result = assess_readiness("thesis", {"submitted": True}, reqs, rules)
# result.overall_status == ReadinessStatus.READY
```

### Example B — conditional requirement applies and is missing

Context `{"needs_lab": True}` with conditional rule on `needs_lab` and main field `lab_induction` absent:

- condition → `met`
- main rule → `unknown`, `missing_information=["lab_induction"]`
- overall → `needs_information`

With `{"needs_lab": False}` the requirement is `not_applicable`.

### Example C — manual verification

```python
rules = [RequirementRule(
    requirement_id="portfolio_review",
    rule=EvaluationRule(
        kind=EvaluationKind.MANUAL,
        instructions="Reviewer must inspect the portfolio.",
    ),
)]
result = assess_readiness("scholarship", {"portfolio": "file.pdf"}, reqs, rules)
# result.overall_status == ReadinessStatus.REQUIRES_MANUAL_VERIFICATION
```

### Example D — unverified rule cannot make ready

An unverified/conflicting candidate with a boolean rule that would evaluate true still returns `unknown` and overall `indeterminate` when no authoritative required items exist.

---

## 6. Testing

Added `tests/test_readiness_assessment.py` with **27 tests** using synthetic workflows and contexts (`thesis`, `scholarship`, `exchange`) rather than KP examples. Coverage includes:

- met / not-met / unknown / not-applicable outcomes;
- optional and conditional behavior, including unknown applicability;
- manual verification and optional manual non-blocking;
- unverified, conflicting, and outdated rules never evaluated as authoritative;
- boolean, numeric threshold, enum, and presence rules;
- all overall readiness statuses and precedence;
- no-authoritative-required and conditional-only indeterminate cases;
- mixed outcomes, source provenance preservation, deterministic repeated calls;
- workflow ID / definition input, `StudentContext` and mapping contexts;
- rejection of workflow mismatch, duplicate requirements/rules, unknown rule IDs, and misplaced condition evaluators;
- source scan confirming `planner/assessment.py` has no domain imports, no KP references, and no `kp` text.

Full regression run:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Result: **136 tests, 136 passed, 0 failed, 0 skipped, 0 errors (8.116 s, exit 0)**.

Integrity:
- `git diff --name-only -- index`: empty.
- `scripts/build_manifest.py --check`: `Manifest up to date (34 documents).`
- No changes to index files, manifest, embeddings, source documents, UI, workflows, or conversation routing.

---

## 7. Limitations

- The engine does not automatically extract student information; callers supply the context.
- Rules are explicit and limited to the supported deterministic kinds. Unsupported logic must be represented as `manual`.
- A conditional requirement needs both its descriptive `applicable_conditions` and an explicit condition evaluator; without an evaluator it remains `unknown`.
- The engine does not validate requirement provenance against the index itself; use `validate_requirement_provenance` from `planner/requirements.py`.
- No KP assessment rules or conversation integration exist yet. The verified KP dataset is intentionally not wired into the engine in this milestone.
- The legacy `ReadinessAssessment` / `RequirementItem` plan summary models remain unchanged and separate from this richer engine result.
