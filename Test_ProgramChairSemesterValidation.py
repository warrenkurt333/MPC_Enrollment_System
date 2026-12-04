import unittest

from BE_ProgramChair import _normalize_semester, _subject_semester_violations


class ProgramChairSemesterValidationTests(unittest.TestCase):
    def test_semester_labels_are_normalized(self):
        self.assertEqual(_normalize_semester("First Semester"), "firstsemester")
        self.assertEqual(_normalize_semester("1st Semester"), "firstsemester")
        self.assertEqual(_normalize_semester("2nd Sem"), "secondsemester")

    def test_subjects_matching_selected_period_are_allowed(self):
        subjects = [
            {"subject_code": "MATH1", "semester": "First Semester"},
            {"subject_code": "PE1", "semester": "1st Semester"},
        ]
        self.assertEqual(
            _subject_semester_violations("First Semester", subjects),
            []
        )

    def test_subjects_from_another_semester_are_rejected(self):
        subjects = [
            {"subject_code": "MATH1", "semester": "First Semester"},
            {"subject_code": "CpE03", "semester": "Second Semester"},
            {"subject_code": "NSTP2", "semester": "Second Semester"},
        ]
        self.assertEqual(
            _subject_semester_violations("First Semester", subjects),
            ["CpE03 (Second Semester)", "NSTP2 (Second Semester)"]
        )

    def test_missing_period_semester_is_rejected(self):
        self.assertEqual(
            _subject_semester_violations("", [
                {"subject_code": "MATH1", "semester": "First Semester"}
            ]),
            ["The selected academic period has no valid semester configured."]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
