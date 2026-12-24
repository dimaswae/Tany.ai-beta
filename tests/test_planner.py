"""Unit tests for the generic Academic Planner domain foundation."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner import (
    AcademicPlan,
    PlanStatus,
    PlanTask,
    PlanType,
    ReadinessAssessment,
    ReadinessStatus,
    RequirementItem,
    StudentContext,
    TaskPriority,
    TaskStatus,
    detect_dependency_cycles,
    transition_status,
    validate_citations,
    validate_date_ordering,
    validate_plan,
    validate_readiness_consistency,
)


class TestPlannerFoundation(unittest.TestCase):
    def _sample_plan(self, tasks=None, readiness=None, citations=None) -> AcademicPlan:
        return AcademicPlan(
            plan_id="plan-1",
            plan_type=PlanType.ACADEMIC_PROCEDURE,
            title="Contoh Rencana",
            goal="Menyelesaikan administrasi",
            student_context=StudentContext(program="Informatika", semester=5),
            readiness=readiness,
            tasks=tasks
            if tasks is not None
            else [
                PlanTask(
                    task_id="t1",
                    title="Tugas 1",
                    priority=TaskPriority.HIGH,
                    status=TaskStatus.PENDING,
                    due_date=date(2026, 1, 10),
                    source_citations=["D021"],
                ),
                PlanTask(
                    task_id="t2",
                    title="Tugas 2",
                    dependencies=["t1"],
                    due_date=date(2026, 1, 20),
                ),
            ],
            citations=citations if citations is not None else ["D021"],
        )

    def test_valid_plan_and_task(self):
        plan = self._sample_plan()
        res = validate_plan(plan, valid_sources={"D021"})
        self.assertTrue(res.ok)
        self.assertEqual(res.errors, [])

    def test_invalid_status_and_plan_type(self):
        with self.assertRaises(ValidationError):
            AcademicPlan(
                plan_id="p",
                plan_type="unknown_type",
                title="T",
                goal="G",
            )
        with self.assertRaises(ValidationError):
            AcademicPlan(
                plan_id="p",
                plan_type=PlanType.PERSONAL_ACADEMIC,
                title="T",
                goal="G",
                status="not_a_status",
            )

    def test_missing_required_fields(self):
        with self.assertRaises(ValidationError):
            AcademicPlan(plan_type=PlanType.PERSONAL_ACADEMIC, title="T", goal="G")

    def test_duplicate_task_ids(self):
        plan = self._sample_plan(
            tasks=[
                PlanTask(task_id="dup", title="A"),
                PlanTask(task_id="dup", title="B"),
            ]
        )
        res = validate_plan(plan)
        self.assertFalse(res.ok)
        self.assertIn("Duplicate task_id: dup", res.errors[0])

    def test_unknown_dependency(self):
        plan = self._sample_plan(
            tasks=[PlanTask(task_id="t1", title="A", dependencies=["missing"])]
        )
        res = validate_plan(plan)
        self.assertFalse(res.ok)
        self.assertIn("unknown task 'missing'", res.errors[0])

    def test_circular_dependency(self):
        tasks = [
            PlanTask(task_id="a", title="A", dependencies=["b"]),
            PlanTask(task_id="b", title="B", dependencies=["a"]),
        ]
        errors = detect_dependency_cycles(tasks)
        self.assertTrue(errors)
        self.assertIn("Dependency cycle detected", errors[0])

    def test_citation_validation_all_levels(self):
        readiness = ReadinessAssessment(
            overall_status=ReadinessStatus.UNKNOWN,
            unknown_requirements=[
                RequirementItem(
                    requirement_id="r1",
                    description="Syarat X",
                    citations=["BAD_REQ"],
                )
            ],
            citations=["BAD_READINESS"],
        )
        plan = self._sample_plan(readiness=readiness, citations=["BAD_PLAN"])
        errs = validate_citations(plan, {"D021"})
        self.assertEqual(len(errs), 3)

    def test_invalid_date_ordering(self):
        tasks = [
            PlanTask(task_id="t1", title="A", due_date=date(2026, 2, 1)),
            PlanTask(
                task_id="t2",
                title="B",
                dependencies=["t1"],
                due_date=date(2026, 1, 1),
            ),
        ]
        errs = validate_date_ordering(tasks)
        self.assertEqual(len(errs), 1)
        self.assertIn("precedes dependency", errs[0])

    def test_readiness_consistency(self):
        bad_ready = ReadinessAssessment(
            overall_status=ReadinessStatus.READY,
            unmet_requirements=[
                RequirementItem(requirement_id="r1", description="Belum")
            ],
        )
        self.assertTrue(validate_readiness_consistency(bad_ready))
        bad_not_ready = ReadinessAssessment(overall_status=ReadinessStatus.NOT_READY)
        self.assertTrue(validate_readiness_consistency(bad_not_ready))

    def test_lifecycle_transitions(self):
        plan = self._sample_plan()
        ready = transition_status(plan, PlanStatus.READY_FOR_ANALYSIS)
        analyzing = transition_status(ready, PlanStatus.ANALYZING)
        generated = transition_status(analyzing, PlanStatus.PLAN_GENERATED)
        self.assertEqual(generated.status, PlanStatus.PLAN_GENERATED)
        with self.assertRaises(ValueError):
            transition_status(plan, PlanStatus.PLAN_GENERATED)

    def test_serialization_roundtrip(self):
        plan = self._sample_plan()
        data = plan.to_dict()
        restored = AcademicPlan.from_dict(data)
        self.assertEqual(restored.plan_id, plan.plan_id)
        self.assertEqual(restored.plan_type, PlanType.ACADEMIC_PROCEDURE)
        self.assertEqual(restored.status, PlanStatus.COLLECTING_INFORMATION)
        self.assertEqual(len(restored.tasks), 2)


if __name__ == "__main__":
    unittest.main()
