# Tany.AI — KP Readiness Assessment Integration (Milestone 4.7)

- **Date:** 2026-12-24
- **Adapter:** `planner/workflows/kp_assessment.py`
- **Generic engine:** `planner/assessment.py` (unchanged in this milestone)
- **Scope:** Integration of the existing official KP requirements dataset with the generic deterministic readiness engine, including an explicit policy-coverage safeguard.
- **Not in scope:** KP task/timeline/action-plan generation, conversational integration, new workflows, LLM eligibility decisions, database/UI changes, embedding regeneration, or index/manifest modifications.

---

## 1. Architecture

```text
student_context (existing KP context mapping or StudentContext)
        |
        v
assess_kp_readiness(...)
  |-- get_kp_requirements()          -> 17 verified official KP requirements
  |-- get_kp_assessment_rules()      -> 1 numeric + 16 manual bound rules
  |-- assess_readiness("kp", ...)    -> generic AssessmentResult (unchanged engine)
  |-- get_kp_policy_gaps()           -> 4 unverified regular-KP candidates
  |-- _apply_policy_coverage_safeguard(...)
        |
        v
KPAssessmentResult
  ├── workflow_id = "kp"
  ├── overall_status
  ├── definitive_readiness_conclusion_possible
  ├── explanation
  ├── generic_assessment: AssessmentResult (complete, unmodified generic result)
  ├── unresolved_policy_gaps: list[Requirement]
  ├── policy_gap_explanation
  └── mbkm_scope_note
```

`KPAssessmentResult` also exposes read-only convenience properties that forward the complete generic result:

- `requirement_results`
- `blocking_requirement_ids`
- `missing_information`
- `manual_verification_requirement_ids`

No information from the generic result is removed. The generic engine remains workflow-independent and has no KP imports or fields.

### Public API

- `assess_kp_readiness(student_context) -> KPAssessmentResult`
- `get_kp_assessment_rules() -> list[RequirementRule]`
- `get_kp_policy_gaps() -> list[Requirement]`
- `KPAssessmentResult`

These are also re-exported from `planner.workflows`.

The adapter accepts the existing KP context dictionary/mapping (or `StudentContext`) and does not mutate the supplied context, requirement dataset, or rules.

---

## 2. Requirement-to-Rule Mapping

All 17 verified requirements receive a deterministic engine rule. No unverified or conflicting MBKM candidate receives a rule.

| Requirement ID | Classification | Rule mapping | Source |
|---|---|---|---|
| `kp_registration_window` | mandatory | manual verification | D026 hlm. 2 |
| `kp_initial_guidance` | mandatory | manual verification | D026 hlm. 2 |
| `kp_proposal_template` | mandatory | manual verification | D026 hlm. 2 |
| `kp_proposal_and_cover_letter_submission` | mandatory | manual verification | D026 hlm. 3 |
| `kp_acceptance_letter_archive` | conditional | manual condition + manual verification | D026 hlm. 3 |
| `kp_max_duration_three_months` | mandatory | numeric threshold: `target_duration <= 3` (months) | D001 hlm. 2 |
| `kp_logbook_weekly` | mandatory | manual verification | D001 hlm. 2 |
| `kp_final_report_two_weeks` | mandatory | manual verification | D001 hlm. 2 |
| `kp_permit_request_form_sipandu` | conditional | manual condition + manual verification | D034 hlm. 14 |
| `kp_seminar_online_registration` | mandatory | manual verification | D017 hlm. 2 |
| `kp_seminar_draft_report_approved` | mandatory | manual verification | D017 hlm. 2 |
| `kp_seminar_completion_certificate_optional` | optional | manual verification (never blocking) | D017 hlm. 2 |
| `kp_seminar_logbook_signed_complete` | mandatory | manual verification | D017 hlm. 2 |
| `kp_seminar_completion_letter` | mandatory | manual verification | D017 hlm. 2 |
| `kp_seminar_presentation_preparation` | mandatory | manual verification | D021 hlm. 2 |
| `kp_seminar_final_report_one_week` | mandatory | manual verification | D021 hlm. 2 |
| `kp_seminar_assessment_file_one_week` | mandatory | manual verification | D021 hlm. 3 |

### Why only one automatic rule?

The existing KP student context contains only candidate gathering fields, not procedural completion statuses. The only verified requirement directly comparable to an existing context field is the maximum three-month duration against `target_duration`.

- Numeric `target_duration` values are interpreted as months for this rule.
- Missing, blank, or non-numeric `target_duration` remains `unknown`; it is not coerced.
- All procedural, document, deadline, and approval requirements require manual verification because the context has no verified completion evidence.
- Both conditional requirements have explicit manual applicability conditions; they are not assumed applicable or satisfied.
- The optional completion certificate is represented as an optional manual item and never enters `blocking_requirement_ids`.

### Existing KP context fields not used as thresholds

| Context field | Handling |
|---|---|
| `program_study` | No verified KP eligibility rule in indexed corpus; not evaluated. |
| `current_semester` | No verified regular-KP minimum semester; unresolved policy gap. |
| `completed_sks` | No verified regular-KP minimum SKS; unresolved policy gap. |
| `gpa` | No verified regular-KP minimum GPA/IPK; unresolved policy gap. |
| `prerequisite_courses` | No verified regular-KP prerequisite list; unresolved policy gap. |
| `target_start_date` | Does not establish the registration submission date; not used for `kp_registration_window`. |
| `internship_location` | No verified KP rule threshold. |
| `prospective_company` | No verified KP rule; does not prove acceptance letter or permit request submission. |

No SKS, semester, GPA/IPK, or prerequisite-course threshold was inferred.

---

## 3. Policy-Coverage Safeguard

`get_kp_policy_gaps()` returns the four unverified regular-KP candidates:

1. `kp_candidate_minimum_sks`
2. `kp_candidate_minimum_semester_regular`
3. `kp_candidate_minimum_gpa`
4. `kp_candidate_prerequisite_courses`

These are passed separately as `unresolved_policy_gaps`; they are never passed to the generic engine as student requirements and are never counted as missing student information or satisfied requirements.

Final status rules in the adapter:

| Generic assessment status | Policy gaps present? | Adapter overall status |
|---|---|---|
| `not_ready` | yes | `not_ready` (confirmed unmet verified requirement wins) |
| `ready` | yes | `indeterminate` (policy safeguard override) |
| `indeterminate` | yes | `indeterminate` |
| `needs_information` | yes | `needs_information` plus policy-gap explanation |
| `requires_manual_verification` | yes | `requires_manual_verification` plus policy-gap explanation |
| `ready` / `not_ready` | no | unchanged |
| `needs_information` / `requires_manual_verification` | no | unchanged |

Consequences:

- A generic `ready` result can never bypass the safeguard; it becomes `indeterminate` while policy gaps exist.
- A confirmed unmet verified mandatory requirement remains `not_ready`, even when policies are unresolved.
- Missing student information and manual verification remain distinguishable from missing official policy evidence.
- `definitive_readiness_conclusion_possible` is true only when there are no unresolved policy gaps and the final status is `ready` or `not_ready`. With the current dataset it is always false.

The result exposes both `policy_gap_explanation` and the individual candidate `Requirement` records with their titles, descriptions, and unverified status.

---

## 4. MBKM Scope Boundary

The MBKM Magang/Praktik Kerja semester conflict (`kp_candidate_mbkm_magang_minimum_semester`: D028 hlm. 24 semester 5 vs D023 hlm. 2 semester 7) is outside regular KP scope.

- It is not included in assessment rules.
- It is not included in `unresolved_policy_gaps`.
- It is not evaluated against `current_semester`.
- Semester 5 and semester 7 contexts produce identical assessment results.
- `mbkm_scope_note` explicitly states the exclusion and that the conflict was not resolved by assumption.

---

## 5. Assessment Result Contract

`KPAssessmentResult` provides:

- workflow ID (`kp`);
- overall readiness status;
- whether a definitive readiness conclusion is possible;
- overall explanation;
- complete nested `generic_assessment` (`AssessmentResult`) preserving requirement results, classification, verification status, explanations, student evidence, source references, missing information, blocking IDs, and manual verification IDs;
- `unresolved_policy_gaps`;
- `policy_gap_explanation`;
- `mbkm_scope_note`;
- forwarding properties for requirement results, blocking IDs, missing information, and manual verification IDs.

---

## 6. Example Outcomes

### Incomplete context: `{}`

- `kp_max_duration_three_months` → `unknown`, missing `target_duration`
- Procedural requirements → `unknown` with manual-verification explanation
- Overall → `needs_information`
- `definitive_readiness_conclusion_possible = False`
- Four policy gaps remain unresolved.

### Matching duration evidence: `{"target_duration": 3}`

- `kp_max_duration_three_months` → `met` with student evidence `{"target_duration": 3}` and D001 hlm. 2 provenance
- Procedural requirements remain `unknown` requiring manual verification
- Overall → `requires_manual_verification`
- Four policy gaps remain unresolved.

### Confirmed unmet requirement: `{"target_duration": 4}`

- `kp_max_duration_three_months` → `not_met`
- `blocking_requirement_ids = ["kp_max_duration_three_months"]`
- Overall → `not_ready`, even with unresolved policy gaps and manual items
- Four policy gaps still reported.

### Generic engine mocked as `ready`

- Adapter overrides overall to `indeterminate`
- Explanation states unresolved policy gaps could materially affect eligibility
- Nested `generic_assessment.overall_status` remains `ready`, proving the override is isolated in the KP adapter.

### Optional certificate

- `kp_seminar_completion_certificate_optional` → `unknown`, manual required, classification `optional`
- Not in `blocking_requirement_ids`; listed in `manual_verification_requirement_ids`.

---

## 7. Tests

Added `tests/test_kp_readiness_assessment.py` with **18 tests** using synthetic student contexts and the actual KP requirement dataset:

- verified mandatory requirement matching/unmet/missing evidence;
- manual verification unresolved and deterministic repeated results;
- optional requirements not blocking;
- conditional requirements with explicit manual applicability conditions;
- unverified and conflicting requirements never authoritative;
- MBKM semester values not affecting regular KP;
- all four regular policy gaps retained separately from student information;
- generic `ready` overridden by policy safeguard;
- confirmed unmet requirement remains `not_ready` when policies unresolved;
- provenance and nested generic result preservation;
- incomplete context handling;
- no mutation of context, requirement dataset, or rules;
- conservative rule mapping coverage (one numeric, sixteen manual, no candidate thresholds);
- policy gap retrieval excluding MBKM;
- invalid context type rejection.

These tests were executed. No live Gemini call or live conversational workflow was run.

### Results

- New tests: **18 tests, 18 passed**.
- Full suite `.venv\Scripts\python.exe -m unittest discover -s tests -v` → **154 tests, 154 passed, 0 failed, 0 skipped, 0 errors (8.019 s, exit 0)**.
- `git diff --name-only -- index`: empty.
- `scripts/build_manifest.py --check`: `Manifest up to date (34 documents).`
- No dependency changes in this milestone; `requirements.txt` still contains only the prior `langgraph==1.2.25` addition.

---

## 8. Limitations and Unresolved Policy Gaps

- `target_duration` has no enforced unit in the gathering schema; numeric values are treated as months for the duration rule, and non-numeric values remain `unknown`.
- Official regular-KP minimum SKS, minimum semester, minimum GPA/IPK, and prerequisite-course policies remain unverified and unresolved.
- MBKM semester rules remain excluded and conflicting (D028 vs D023); no value was selected.
- Procedural/document requirements cannot be automatically confirmed from the current KP student context and remain manual until a future verified evidence channel exists.
- The generic engine does not validate index provenance at assessment time; provenance was validated in Milestone 4.5 tests and is preserved in results.
- Current policy gaps mean `definitive_readiness_conclusion_possible` is always false for regular KP; `ready` cannot be emitted until official policy evidence is added to the dataset through the normal provenance process.
- No KP readiness result is yet wired into the conversational agent or planner state.
