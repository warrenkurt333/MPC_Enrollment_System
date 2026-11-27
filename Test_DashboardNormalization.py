import sqlite3
import unittest

from BE_Dashboard import _registrar_student_filter


class DashboardNormalizationTests(unittest.TestCase):
    def test_registrar_year_slot_matches_legacy_word_label(self):
        scope = {"program_code": "BSCPE", "slot": "1st Year"}
        where_sql, parameters = _registrar_student_filter(scope)

        connection = sqlite3.connect(":memory:")
        connection.executescript("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                student_type TEXT NOT NULL
            );
            INSERT INTO students VALUES
                (1, 'BS CpE', 'First Year'),
                (2, 'BSCpE', '2nd Year'),
                (3, 'BSECE', '1st Year');
            INSERT INTO enrollment_requests VALUES
                (10, 1, 'Regular'),
                (11, 2, 'Regular'),
                (12, 3, 'Regular');
        """)

        rows = connection.execute(
            f"SELECT s.student_record_id FROM students s WHERE {where_sql}",
            parameters
        ).fetchall()
        connection.close()

        self.assertEqual(rows, [(1,)])

    def test_admin_and_registrar_classification_slots_are_distinct(self):
        irregular_sql, irregular_params = _registrar_student_filter({
            "program_code": "BSCPE",
            "slot": "Irregular",
        })
        transferee_sql, transferee_params = _registrar_student_filter({
            "program_code": "BSCPE",
            "slot": "Transferee",
        })
        self.assertIn("'irregular'", irregular_sql)
        self.assertIn("'transferee'", transferee_sql)
        self.assertEqual(irregular_params, ["BSCPE"])
        self.assertEqual(transferee_params, ["BSCPE"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
