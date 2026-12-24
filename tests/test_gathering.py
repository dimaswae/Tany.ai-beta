"""Unit tests for Milestone 4.2 student information gathering foundation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner import PlanStatus, gather_kp_context


class TestStudentInformationGathering(unittest.TestCase):
    def test_complete_information_ready_for_analysis(self):
        res = gather_kp_context(
            "Persiapan KP",
            new_answers={
                "program_study": "Teknik Informatika",
                "current_semester": 6,
                "completed_sks": 110,
                "gpa": 3.5,
                "prerequisite_courses": ["Pemrograman", "Basis Data"],
                "target_start_date": "2027-02-01",
            },
        )
        self.assertTrue(res.is_complete)
        self.assertEqual(res.status, PlanStatus.READY_FOR_ANALYSIS)
        self.assertEqual(res.missing_required, [])
        self.assertEqual(res.questions, [])

    def test_partial_and_missing_required_fields(self):
        res = gather_kp_context(
            "Persiapan KP",
            new_answers={"program_study": "Teknik Informatika"},
        )
        self.assertFalse(res.is_complete)
        self.assertEqual(res.status, PlanStatus.COLLECTING_INFORMATION)
        self.assertEqual(
            res.missing_required, ["current_semester", "completed_sks"]
        )
        self.assertEqual(len(res.questions), 2)

    def test_optional_fields_not_blocking(self):
        res = gather_kp_context(
            "Persiapan KP",
            new_answers={
                "program_study": "Teknik Informatika",
                "current_semester": 6,
                "completed_sks": 100,
            },
        )
        self.assertTrue(res.is_complete)
        self.assertEqual(res.status, PlanStatus.READY_FOR_ANALYSIS)
        self.assertIn("gpa", res.unknown_optional)

    def test_invalid_sks_semester_and_date(self):
        res = gather_kp_context(
            "Persiapan KP",
            new_answers={
                "program_study": "Informatika",
                "current_semester": 20,
                "completed_sks": -5,
                "target_start_date": "bukan-tanggal",
            },
        )
        self.assertFalse(res.is_complete)
        self.assertIn("current_semester", res.invalid_fields)
        self.assertIn("completed_sks", res.invalid_fields)
        self.assertIn("target_start_date", res.invalid_fields)

    def test_ambiguous_answers_ignored_and_kept_missing(self):
        res = gather_kp_context(
            "Persiapan KP",
            new_answers={
                "program_study": "belum tahu",
                "current_semester": "?",
                "completed_sks": "",
            },
        )
        self.assertEqual(res.collected, {})
        self.assertEqual(len(res.missing_required), 3)

    def test_multi_turn_preserves_and_updates_context(self):
        turn1 = gather_kp_context(
            "Persiapan KP",
            new_answers={"program_study": "Informatika", "current_semester": 5},
        )
        turn2 = gather_kp_context(
            "Persiapan KP",
            new_answers={
                "current_semester": 6,  # update existing
                "program_study": "Informatika",  # duplicate
                "completed_sks": 108,  # completes required set
            },
            existing_context=turn1.collected,
        )
        self.assertTrue(turn2.is_complete)
        self.assertEqual(turn2.status, PlanStatus.READY_FOR_ANALYSIS)
        self.assertEqual(turn2.collected["program_study"], "Informatika")
        self.assertEqual(turn2.collected["current_semester"], 6)
        self.assertEqual(turn2.collected["completed_sks"], 108)


if __name__ == "__main__":
    unittest.main()
