import unittest

from BE_Curriculum import normalize_curriculum_year_level


class CurriculumYearLevelNormalizationTests(unittest.TestCase):
    def test_normalizes_ordinal_and_word_labels(self):
        cases = {
            "1st Year": "1st Year",
            "First Year": "1st Year",
            "2nd year": "2nd Year",
            "Second Year": "2nd Year",
            "3rd YEAR": "3rd Year",
            "Third Year": "3rd Year",
            "4th year": "4th Year",
            "Fourth Year": "4th Year",
            "Irregular": "Irregular",
            "Transferee": "Transferee",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(
                    normalize_curriculum_year_level(source),
                    expected
                )

    def test_preserves_unknown_labels_without_crashing(self):
        self.assertEqual(
            normalize_curriculum_year_level("Special Program"),
            "Special Program"
        )

    def test_handles_none_and_whitespace(self):
        self.assertEqual(normalize_curriculum_year_level(None), "")
        self.assertEqual(
            normalize_curriculum_year_level("  first year  "),
            "1st Year"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
