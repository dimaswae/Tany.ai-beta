"""Tests for Milestone 4.8 generic deterministic action plan engine."""

from __future__ import annotations

import copy
import re
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner.action_plan import TaskDefinition, TaskTrigger, generate_action_plan
from planner.assessment import (
    AssessmentResult,
    RequirementEvaluation,
    RequirementEvaluationStatus,
)
from planner.models import (
    PlanStatus,
    ReadinessStatus,
    StudentContext,
    TaskKind,
    TaskPriority,
    TaskStatus,
)
from planner.requirements import (
    RequirementClassification,
    VerificationStatus,
)
from planner.validators import validate_plan


def _evaluation(
    requirement_id: str,
    status: RequirementEvaluationStatus,
    *,
    classification: RequirementClassification = RequirementClassification.MANDATORY,
    verification_status: VerificationStatus = VerificationStatus.VERIFIED,
    manual: bool = False,
    missing: list[str] | None = None,
) -> RequirementEvaluation:
    return RequirementEvaluation(
        requirement_id=requirement_id,
        title=f"Requirement {requirement_id}",
        classification=classification,
        verification_status=verification_status,
        status=status,
        explanation=f"Evaluation for {requirement_id}.",
        missing_information=list(missing or []),
        manual_verification_required=manual,
    )


def _assessment(
    workflow_id: str,
    overall: ReadinessStatus,
    evaluations: list[RequirementEvaluation] | None = None,
) -> AssessmentResult:
    return AssessmentResult(
        workflow_id=workflow_id,
        overall_status=overall,
        explanation=f"Assessment for {workflow_id}: {overall.value}.",
        requirement_results=list(evaluations or []),
    )


def _definition(
    task_id: str,
    triggers: list[TaskTrigger],
    *,
    requirement_ids: list[str] | None = None,
    dependencies: list[str] | None = None,
    priority: TaskPriority = TaskPriority.MEDIUM,
    title: str | None = None,
    optional: bool = False,
    manual: bool = False,
    task_kind: TaskKind = TaskKind.ACTIONABLE,
    due_date: date | None = None,
) -> TaskDefinition:
    return TaskDefinition(
        task_id=task_id,
        title=title or f"Task {task_id}",
        description=f"Description for {task_id}.",
        priority=priority,
        requirement_ids=list(requirement_ids or []),
        triggers=list(triggers),
        dependencies=list(dependencies or []),
        optional=optional,
        manual_verification_required=manual,
        task_kind=task_kind,
        due_date=due_date,
    )


class TestActionPlanGeneration(unittest.TestCase):
    def test_not_ready_generates_task_for_confirmed_unmet_requirement(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NOT_READY,
            [_evaluation("proposal", RequirementEvaluationStatus.NOT_MET)],
        )
        plan = generate_action_plan(
            SimpleNamespace(workflow_id="thesis", display_name="Thesis"),
            assessment,
            [
                _definition(
                    "submit_proposal",
                    [TaskTrigger.REQUIREMENT_NOT_MET],
                    requirement_ids=["proposal"],
                    priority=TaskPriority.HIGH,
                )
            ],
        )
        self.assertEqual(plan.status, PlanStatus.PLAN_GENERATED)
        self.assertEqual(plan.assessment_status, ReadinessStatus.NOT_READY)
        self.assertEqual(plan.workflow_id, "thesis")
        self.assertEqual(len(plan.tasks), 1)
        task = plan.tasks[0]
        self.assertEqual(task.task_id, "submit_proposal")
        self.assertEqual(task.status, TaskStatus.PENDING)
        self.assertEqual(task.priority, TaskPriority.HIGH)
        self.assertEqual(task.requirement_ids, ["proposal"])
        self.assertTrue(validate_plan(plan).ok)

    def test_needs_information_generates_information_gathering_tasks(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NEEDS_INFORMATION,
            [
                _evaluation(
                    "credits",
                    RequirementEvaluationStatus.UNKNOWN,
                    missing=["completed_credits"],
                )
            ],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "provide_credits",
                    [TaskTrigger.REQUIREMENT_UNKNOWN],
                    requirement_ids=["credits"],
                    priority=TaskPriority.MEDIUM,
                ),
                _definition(
                    "collect_missing_items",
                    [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                    priority=TaskPriority.LOW,
                ),
            ],
        )
        self.assertEqual(
            [task.task_id for task in plan.tasks],
            ["provide_credits", "collect_missing_items"],
        )
        self.assertEqual(plan.assessment_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertTrue(validate_plan(plan).ok)

    def test_requires_manual_verification_generates_manual_tasks_only_for_manual_results(self):
        assessment = _assessment(
            "scholarship",
            ReadinessStatus.REQUIRES_MANUAL_VERIFICATION,
            [
                _evaluation(
                    "transcript",
                    RequirementEvaluationStatus.UNKNOWN,
                    manual=True,
                )
            ],
        )
        plan = generate_action_plan(
            "scholarship",
            assessment,
            [
                _definition(
                    "verify_transcript",
                    [TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION],
                    requirement_ids=["transcript"],
                    manual=True,
                ),
                _definition(
                    "collect_unknown_info",
                    [TaskTrigger.REQUIREMENT_UNKNOWN],
                    requirement_ids=["transcript"],
                ),
            ],
        )
        self.assertEqual([task.task_id for task in plan.tasks], ["verify_transcript"])
        task = plan.tasks[0]
        self.assertTrue(task.manual_verification_required)
        self.assertEqual(plan.assessment_status, ReadinessStatus.REQUIRES_MANUAL_VERIFICATION)
        self.assertTrue(validate_plan(plan).ok)

    def test_indeterminate_generates_explicit_uncertainty_resolution_task(self):
        assessment = _assessment("exchange", ReadinessStatus.INDETERMINATE)
        plan = generate_action_plan(
            "exchange",
            assessment,
            [
                _definition(
                    "confirm_policy",
                    [TaskTrigger.ASSESSMENT_INDETERMINATE],
                    task_kind=TaskKind.INFORMATIONAL,
                ),
                _definition(
                    "needs_info_task",
                    [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                ),
            ],
        )
        self.assertEqual([task.task_id for task in plan.tasks], ["confirm_policy"])
        self.assertEqual(plan.tasks[0].task_kind, TaskKind.INFORMATIONAL)
        self.assertEqual(plan.assessment_status, ReadinessStatus.INDETERMINATE)
        self.assertNotEqual(plan.assessment_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertTrue(validate_plan(plan).ok)

    def test_ready_generates_only_explicit_next_step_tasks(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.READY,
            [_evaluation("proposal", RequirementEvaluationStatus.MET)],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "schedule_kickoff",
                    [TaskTrigger.ASSESSMENT_READY],
                    task_kind=TaskKind.ACTIONABLE,
                ),
                _definition(
                    "submit_missing",
                    [TaskTrigger.REQUIREMENT_NOT_MET],
                    requirement_ids=["proposal"],
                ),
            ],
        )
        self.assertEqual([task.task_id for task in plan.tasks], ["schedule_kickoff"])
        self.assertEqual(plan.assessment_status, ReadinessStatus.READY)
        self.assertEqual(plan.status, PlanStatus.PLAN_GENERATED)
        self.assertTrue(validate_plan(plan).ok)

    def test_optional_requirement_skipped_by_default_and_allowed_explicitly(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.READY,
            [
                _evaluation(
                    "optional_certificate",
                    RequirementEvaluationStatus.UNKNOWN,
                    classification=RequirementClassification.OPTIONAL,
                    manual=True,
                )
            ],
        )
        skipped = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "verify_certificate",
                    [TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION],
                    requirement_ids=["optional_certificate"],
                    manual=True,
                )
            ],
        )
        self.assertEqual(skipped.tasks, [])

        allowed = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "verify_certificate_optional",
                    [TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION],
                    requirement_ids=["optional_certificate"],
                    optional=True,
                    manual=True,
                )
            ],
        )
        self.assertEqual([task.task_id for task in allowed.tasks], ["verify_certificate_optional"])
        self.assertTrue(allowed.tasks[0].optional)
        self.assertTrue(validate_plan(allowed).ok)

    def test_not_applicable_requirement_never_generates_task(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NOT_READY,
            [
                _evaluation(
                    "conditional_lab",
                    RequirementEvaluationStatus.NOT_APPLICABLE,
                    classification=RequirementClassification.CONDITIONAL,
                )
            ],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "do_lab",
                    [TaskTrigger.REQUIREMENT_UNKNOWN, TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION],
                    requirement_ids=["conditional_lab"],
                    optional=True,
                )
            ],
        )
        self.assertEqual(plan.tasks, [])

    def test_priorities_and_requirement_associations_are_preserved(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NEEDS_INFORMATION,
            [
                _evaluation("r1", RequirementEvaluationStatus.UNKNOWN),
                _evaluation("r2", RequirementEvaluationStatus.UNKNOWN),
            ],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "high_task",
                    [TaskTrigger.REQUIREMENT_UNKNOWN],
                    requirement_ids=["r1", "r2"],
                    priority=TaskPriority.HIGH,
                ),
                _definition(
                    "low_task",
                    [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                    priority=TaskPriority.LOW,
                ),
            ],
        )
        self.assertEqual(plan.tasks[0].priority, TaskPriority.HIGH)
        self.assertEqual(plan.tasks[0].requirement_ids, ["r1", "r2"])
        self.assertEqual(plan.tasks[1].priority, TaskPriority.LOW)
        self.assertEqual(plan.tasks[1].requirement_ids, [])

    def test_multiple_matching_triggers_generate_task_once(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NEEDS_INFORMATION,
            [_evaluation("r1", RequirementEvaluationStatus.UNKNOWN)],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "single_task",
                    [TaskTrigger.REQUIREMENT_UNKNOWN, TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                    requirement_ids=["r1"],
                )
            ],
        )
        self.assertEqual([task.task_id for task in plan.tasks], ["single_task"])

    def test_unverified_requirement_does_not_trigger_requirement_action(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.INDETERMINATE,
            [
                _evaluation(
                    "candidate_rule",
                    RequirementEvaluationStatus.UNKNOWN,
                    verification_status=VerificationStatus.UNVERIFIED,
                )
            ],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "collect_candidate_info",
                    [TaskTrigger.REQUIREMENT_UNKNOWN],
                    requirement_ids=["candidate_rule"],
                ),
                _definition(
                    "confirm_policy",
                    [TaskTrigger.ASSESSMENT_INDETERMINATE],
                ),
            ],
        )
        self.assertEqual([task.task_id for task in plan.tasks], ["confirm_policy"])


class TestDependenciesAndValidation(unittest.TestCase):
    def test_valid_dependencies_are_preserved_and_validated(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition("first", [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION]),
                _definition(
                    "second",
                    [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                    dependencies=["first"],
                ),
            ],
        )
        by_id = {task.task_id: task for task in plan.tasks}
        self.assertEqual(by_id["second"].dependencies, ["first"])
        self.assertEqual(by_id["first"].dependencies, [])
        self.assertTrue(validate_plan(plan).ok)

    def test_circular_dependencies_are_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError) as ctx:
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "a",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["b"],
                    ),
                    _definition(
                        "b",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["a"],
                    ),
                ],
            )
        self.assertIn("cycle", str(ctx.exception).lower())

    def test_missing_dependency_references_are_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError) as ctx:
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "a",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["ghost"],
                    )
                ],
            )
        self.assertIn("unavailable", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "a",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["b"],
                    ),
                    _definition("b", [TaskTrigger.ASSESSMENT_READY]),
                ],
            )
        self.assertIn("unknown task", str(ctx.exception))

    def test_self_dependency_is_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError) as ctx:
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "self",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["self"],
                    )
                ],
            )
        self.assertIn("cycle", str(ctx.exception).lower())

    def test_duplicate_task_definitions_are_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        definition = _definition("dup", [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION])
        with self.assertRaises(ValueError):
            generate_action_plan("thesis", assessment, [definition, definition])

    def test_requirement_trigger_requires_requirement_ids(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError):
            generate_action_plan(
                "thesis",
                assessment,
                [_definition("bad", [TaskTrigger.REQUIREMENT_UNKNOWN])],
            )

    def test_unknown_requirement_reference_is_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError):
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "bad",
                        [TaskTrigger.REQUIREMENT_UNKNOWN],
                        requirement_ids=["missing_requirement"],
                    )
                ],
            )

    def test_workflow_assessment_mismatch_is_rejected(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError):
            generate_action_plan("scholarship", assessment, [])

    def test_invalid_due_date_ordering_is_rejected_by_existing_validator(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        with self.assertRaises(ValueError) as ctx:
            generate_action_plan(
                "thesis",
                assessment,
                [
                    _definition(
                        "first",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        due_date=date(2027, 2, 1),
                    ),
                    _definition(
                        "second",
                        [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        dependencies=["first"],
                        due_date=date(2027, 1, 1),
                    ),
                ],
            )
        self.assertIn("precedes dependency", str(ctx.exception))


class TestDeadlinesLifecycleAndIsolation(unittest.TestCase):
    def test_no_due_dates_are_invented_and_plans_work_without_deadlines(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition("task_a", [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION]),
                _definition("task_b", [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION]),
            ],
        )
        self.assertTrue(all(task.due_date is None for task in plan.tasks))
        self.assertTrue(validate_plan(plan).ok)

    def test_explicit_due_date_is_preserved(self):
        assessment = _assessment("thesis", ReadinessStatus.NEEDS_INFORMATION)
        due = date(2027, 3, 15)
        plan = generate_action_plan(
            "thesis",
            assessment,
            [
                _definition(
                    "dated_task",
                    [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                    due_date=due,
                )
            ],
        )
        self.assertEqual(plan.tasks[0].due_date, due)

    def test_generated_plan_is_not_marked_ready_and_preserves_assessment_status(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NOT_READY,
            [_evaluation("r1", RequirementEvaluationStatus.NOT_MET)],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [_definition("fix", [TaskTrigger.REQUIREMENT_NOT_MET], requirement_ids=["r1"])],
        )
        self.assertEqual(plan.status, PlanStatus.PLAN_GENERATED)
        self.assertEqual(plan.assessment_status, ReadinessStatus.NOT_READY)
        self.assertNotEqual(plan.assessment_status, ReadinessStatus.READY)

    def test_task_completion_does_not_change_requirement_verification_status(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NOT_READY,
            [_evaluation("r1", RequirementEvaluationStatus.NOT_MET)],
        )
        plan = generate_action_plan(
            "thesis",
            assessment,
            [_definition("fix", [TaskTrigger.REQUIREMENT_NOT_MET], requirement_ids=["r1"])],
        )
        completed = plan.model_copy(
            update={
                "tasks": [
                    plan.tasks[0].model_copy(update={"status": TaskStatus.DONE})
                ]
            }
        )
        self.assertEqual(completed.tasks[0].status, TaskStatus.DONE)
        self.assertEqual(completed.assessment_status, ReadinessStatus.NOT_READY)
        self.assertEqual(
            assessment.requirement_results[0].verification_status,
            VerificationStatus.VERIFIED,
        )
        self.assertTrue(validate_plan(completed).ok)

    def test_empty_task_definitions_are_safe(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.INDETERMINATE,
            [_evaluation("r1", RequirementEvaluationStatus.UNKNOWN)],
        )
        for definitions in ([], None):
            with self.subTest(definitions=definitions):
                plan = generate_action_plan("thesis", assessment, definitions)
                self.assertEqual(plan.tasks, [])
                self.assertEqual(plan.status, PlanStatus.PLAN_GENERATED)
                self.assertEqual(plan.assessment_status, ReadinessStatus.INDETERMINATE)
                self.assertTrue(validate_plan(plan).ok)

    def test_multiple_workflow_ids_and_no_domain_specific_imports(self):
        for workflow_id in ("thesis", "scholarship", "lab_access"):
            with self.subTest(workflow_id=workflow_id):
                assessment = _assessment(workflow_id, ReadinessStatus.NEEDS_INFORMATION)
                plan = generate_action_plan(
                    workflow_id,
                    assessment,
                    [
                        _definition(
                            "collect",
                            [TaskTrigger.ASSESSMENT_NEEDS_INFORMATION],
                        )
                    ],
                )
                self.assertEqual(plan.workflow_id, workflow_id)
                self.assertEqual([task.task_id for task in plan.tasks], ["collect"])

        source = (ROOT / "planner" / "action_plan.py").read_text(encoding="utf-8").lower()
        for forbidden in (
            "planner.workflows",
            "kp_requirements",
            "kp_context",
            "kerja praktek",
            "skripsi",
            "mbkm",
        ):
            self.assertNotIn(forbidden, source)
        self.assertIsNone(re.search(r"\bkp\b", source))

    def test_original_assessment_workflow_context_and_definitions_are_not_mutated(self):
        assessment = _assessment(
            "thesis",
            ReadinessStatus.NEEDS_INFORMATION,
            [_evaluation("r1", RequirementEvaluationStatus.UNKNOWN)],
        )
        workflow = SimpleNamespace(workflow_id="thesis", display_name="Thesis")
        context = {"completed_credits": 100, "tags": ["a", "b"]}
        definitions = [
            _definition(
                "collect_credits",
                [TaskTrigger.REQUIREMENT_UNKNOWN],
                requirement_ids=["r1"],
                priority=TaskPriority.HIGH,
            )
        ]
        assessment_before = assessment.model_dump()
        workflow_before = copy.deepcopy(workflow)
        context_before = copy.deepcopy(context)
        definitions_before = [definition.model_dump() for definition in definitions]

        plan = generate_action_plan(
            workflow,
            assessment,
            definitions,
            student_context=context,
        )

        self.assertEqual(assessment.model_dump(), assessment_before)
        self.assertEqual(workflow, workflow_before)
        self.assertEqual(context, context_before)
        self.assertEqual(
            [definition.model_dump() for definition in definitions],
            definitions_before,
        )
        self.assertEqual(plan.student_context.metadata, context)

    def test_student_context_object_is_copied_without_shared_metadata_mutation(self):
        assessment = _assessment("thesis", ReadinessStatus.READY)
        context = StudentContext(program="Informatics", semester=4, metadata={"flag": True})
        plan = generate_action_plan("thesis", assessment, [], student_context=context)
        plan.student_context.metadata["flag"] = False

        self.assertTrue(context.metadata["flag"])
        self.assertEqual(context.program, "Informatics")
        self.assertEqual(context.semester, 4)

    def test_default_plan_metadata_and_explicit_overrides(self):
        assessment = _assessment("thesis", ReadinessStatus.READY)
        plan = generate_action_plan("thesis", assessment, [])
        self.assertEqual(plan.plan_id, "thesis_action_plan")
        self.assertEqual(plan.title, "thesis Action Plan")
        self.assertIn("ready", plan.goal)
        self.assertIsNone(plan.readiness)
        self.assertTrue(validate_plan(plan).ok)

        custom = generate_action_plan(
            "thesis",
            assessment,
            [],
            plan_id="custom-id",
            title="Custom Title",
            goal="Custom Goal",
        )
        self.assertEqual(custom.plan_id, "custom-id")
        self.assertEqual(custom.title, "Custom Title")
        self.assertEqual(custom.goal, "Custom Goal")

    def test_old_plan_data_without_new_fields_still_loads(self):
        from planner.models import AcademicPlan, PlanType

        legacy = AcademicPlan(
            plan_id="old",
            plan_type=PlanType.ACADEMIC_PROCEDURE,
            title="Old",
            goal="Old goal",
        )
        data = legacy.model_dump(mode="json")
        for field in ("workflow_id", "assessment_status"):
            data.pop(field, None)
        for task in data.get("tasks", []):
            task.pop("requirement_ids", None)
            task.pop("task_kind", None)
            task.pop("manual_verification_required", None)
            task.pop("optional", None)
        restored = AcademicPlan.model_validate(data)
        self.assertIsNone(restored.workflow_id)
        self.assertIsNone(restored.assessment_status)


if __name__ == "__main__":
    unittest.main()
