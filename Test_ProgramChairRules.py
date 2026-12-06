import unittest
from unittest.mock import Mock

from BE_ProgramChairRules import _corequisite_warnings, _subject_rule_violations


class ProgramChairRulesTests(unittest.TestCase):
    def test_unmatched_corequisite_produces_review_warning(self):
        cursor = Mock()
        subject = {
            "subject_code": "CPE201",
            "corequisite": "UNKNOWN999",
        }
        warnings = _corequisite_warnings(
            cursor,
            10,
            subject,
            [
                {
                    "curriculum_subject_id": 101,
                    "subject_code": "CPE101",
                    "subject_title": "Introduction to Computing",
                }
            ],
            set(),
        )
        self.assertEqual(len(warnings), 1)
        self.assertIn("could not be uniquely matched", warnings[0])
        cursor.execute.assert_not_called()

    def test_ambiguous_corequisite_produces_review_warning(self):
        cursor = Mock()
        subject = {"subject_code": "CPE201", "corequisite": "Shared Course"}
        curriculum = [
            {"curriculum_subject_id": 101, "subject_code": "CPE101", "subject_title": "Shared Course"},
            {"curriculum_subject_id": 102, "subject_code": "ECE101", "subject_title": "Shared Course"},
        ]
        warnings = _corequisite_warnings(cursor, 10, subject, curriculum, set())
        self.assertEqual(len(warnings), 1)
        self.assertIn("could not be uniquely matched", warnings[0])

    def test_selected_corequisite_is_satisfied_concurrently(self):
        cursor = Mock()
        subject = {"subject_code": "CPE201", "corequisite": "MATH101"}
        curriculum = [
            {"curriculum_subject_id": 101, "subject_code": "MATH101", "subject_title": "College Algebra"}
        ]
        warnings = _corequisite_warnings(cursor, 10, subject, curriculum, {101})
        self.assertEqual(warnings, [])
        cursor.execute.assert_not_called()

    def test_missing_corequisite_grade_produces_warning(self):
        cursor = Mock()
        cursor.fetchall.return_value = []
        subject = {"subject_code": "CPE201", "corequisite": "MATH101"}
        curriculum = [
            {"curriculum_subject_id": 101, "subject_code": "MATH101", "subject_title": "College Algebra"}
        ]
        warnings = _corequisite_warnings(cursor, 10, subject, curriculum, set())
        self.assertEqual(len(warnings), 1)
        self.assertIn("corequisite not completed", warnings[0])

    def test_subject_rule_violations_include_unsatisfied_prerequisite(self):
        cursor = Mock()
        subject = {
            "subject_code": "CPE201",
            "prerequisite_status": [
                {"satisfied": False, "prerequisite": "CPE101"}
            ],
            "corequisite": "",
        }
        violations = _subject_rule_violations(cursor, 10, [subject], [], set())
        self.assertEqual(len(violations), 1)
        self.assertIn("prerequisite 'CPE101' is not satisfied", violations[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
