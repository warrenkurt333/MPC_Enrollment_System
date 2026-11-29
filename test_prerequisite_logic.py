import unittest

from BE_Grades import _is_passing_grade


class PrerequisiteGradeValidationTests(unittest.TestCase):
    def test_valid_passing_grade_boundaries(self):
        for grade in ("1.00", "2.50", "3.00", 1, 3):
            with self.subTest(grade=grade):
                self.assertTrue(_is_passing_grade(grade))

    def test_failing_grades_are_not_passing(self):
        for grade in ("3.01", "4.00", "5.00", 5):
            with self.subTest(grade=grade):
                self.assertFalse(_is_passing_grade(grade))

    def test_empty_and_non_numeric_values_are_not_passing(self):
        for grade in (None, "", "INC", "DROP", "not-a-grade"):
            with self.subTest(grade=grade):
                self.assertFalse(_is_passing_grade(grade))

    def test_non_finite_values_are_not_passing(self):
        for grade in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(grade=grade):
                self.assertFalse(_is_passing_grade(grade))


if __name__ == "__main__":
    unittest.main()
