import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import (
    get_curriculum_subjects,
    get_full_curriculum,
    get_program_id,
    get_programs,
)


class CurriculumReadQueryTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:curriculum_read_queries_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL,
                program_name TEXT NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                units INTEGER NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                semester TEXT NOT NULL,
                prerequisite TEXT,
                corequisite TEXT,
                display_order INTEGER
            );

            INSERT INTO programs VALUES
                (1, 'BSCpE', 'Computer Engineering'),
                (2, 'BSECE', 'Electronics Engineering');

            INSERT INTO subjects VALUES
                (1, 'CPE102', 'Programming 2', 3),
                (2, 'CPE101', 'Programming 1', 3),
                (3, 'CPE202', 'Data Structures', 3),
                (4, 'CPE103', 'Computing Laboratory', 1),
                (5, 'ECE101', 'Circuit Analysis', 3);

            INSERT INTO curriculum_subjects VALUES
                (1, 1, 1, 'First Year', 'First Semester', NULL, NULL, 2),
                (2, 1, 2, '1st Year', 'First Semester', NULL, NULL, 1),
                (3, 1, 3, 'Second Year', 'Second Semester', 'CPE101', NULL, 1),
                (4, 1, 4, 'First Year', 'Second Semester', 'CPE101', NULL, 1),
                (5, 2, 5, 'First Year', 'First Semester', NULL, NULL, 1);
        """)

        def open_test_connection(*args, **kwargs):
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch("BE_Curriculum.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_get_programs_returns_programs_sorted_by_code(self):
        rows = get_programs()
        self.assertEqual(
            rows,
            [
                (1, "BSCpE", "Computer Engineering"),
                (2, "BSECE", "Electronics Engineering"),
            ],
        )

    def test_get_program_id_matches_code_case_insensitively_and_trims_input(self):
        self.assertEqual(get_program_id("  bscpe  "), 1)
        self.assertEqual(get_program_id("BSECE"), 2)
        self.assertIsNone(get_program_id("UNKNOWN"))

    def test_get_curriculum_subjects_returns_all_program_subjects_in_curriculum_order(self):
        rows = get_curriculum_subjects(" bscpe ")
        self.assertEqual([row[1] for row in rows], [
            "CPE101", "CPE102", "CPE103", "CPE202"
        ])

    def test_get_curriculum_subjects_filters_ordinal_and_word_year_aliases(self):
        ordinal_rows = get_curriculum_subjects("BSCpE", year_level="1st year")
        word_rows = get_curriculum_subjects("BSCpE", year_level="First Year")
        second_year_rows = get_curriculum_subjects("BSCpE", year_level="2nd Year")

        self.assertEqual(
            [row[1] for row in ordinal_rows],
            ["CPE101", "CPE102", "CPE103"],
        )
        self.assertEqual(
            [row[1] for row in word_rows],
            ["CPE101", "CPE102", "CPE103"],
        )
        self.assertEqual([row[1] for row in second_year_rows], ["CPE202"])

    def test_get_curriculum_subjects_filters_semester_case_insensitively(self):
        rows = get_curriculum_subjects(
            "BSCpE", year_level="First Year", semester="second semester"
        )
        self.assertEqual([row[1] for row in rows], ["CPE103"])

    def test_get_curriculum_subjects_returns_empty_for_unknown_program_or_year(self):
        self.assertEqual(get_curriculum_subjects("UNKNOWN"), [])
        self.assertEqual(
            get_curriculum_subjects("BSCpE", year_level="Special Year"),
            [],
        )

    def test_get_full_curriculum_trims_program_code_and_orders_rows(self):
        rows = get_full_curriculum("  bscpe  ")
        self.assertEqual(
            [row[1] for row in rows],
            ["CPE101", "CPE102", "CPE103", "CPE202"],
        )
        self.assertEqual(get_full_curriculum("UNKNOWN"), [])

    def test_curriculum_read_queries_return_empty_when_schema_query_fails(self):
        broken_connection = sqlite3.connect(":memory:")
        with patch("BE_Curriculum.connect_db", return_value=broken_connection):
            self.assertEqual(get_curriculum_subjects("BSCpE"), [])
        broken_connection = sqlite3.connect(":memory:")
        with patch("BE_Curriculum.connect_db", return_value=broken_connection):
            self.assertEqual(get_full_curriculum("BSCpE"), [])


    def test_module_command_line_report_runs_for_both_programs(self):
        import contextlib
        import io
        import runpy

        uri = f"file:curriculum_cli_{id(self)}?mode=memory&cache=shared"
        anchor = sqlite3.connect(uri, uri=True)
        anchor.executescript("""
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT,
                program_name TEXT
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT,
                subject_title TEXT,
                units INTEGER
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER,
                subject_id INTEGER,
                year_level TEXT,
                semester TEXT,
                prerequisite TEXT,
                corequisite TEXT,
                display_order INTEGER
            );
            INSERT INTO programs VALUES (1, 'BSCpE', 'Computer Engineering');
            INSERT INTO programs VALUES (2, 'BSECE', 'Electronics Engineering');
            INSERT INTO subjects VALUES (1, 'CPE101', 'Intro to CpE', 3);
            INSERT INTO subjects VALUES (2, 'ECE101', 'Circuit Analysis', 3);
            INSERT INTO curriculum_subjects VALUES
                (1, 1, 1, '1st Year', 'First Semester', NULL, NULL, 1),
                (2, 2, 2, '1st Year', 'First Semester', NULL, NULL, 1);
        """)
        anchor.commit()

        def connect_shared():
            return sqlite3.connect(uri, uri=True)

        import DB_login
        try:
            with patch.object(DB_login, "connect_db", side_effect=connect_shared), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                runpy.run_module("BE_Curriculum", run_name="__main__")
            rendered = output.getvalue()
            self.assertIn("PROGRAM: BSCpE", rendered)
            self.assertIn("PROGRAM: BSECE", rendered)
            self.assertIn("Total Units: 3", rendered)
        finally:
            anchor.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
