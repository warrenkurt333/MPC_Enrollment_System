import sqlite3
import unittest

from BE_RegistrarAssignments import (
    ensure_registrar_assignment_table,
    get_assignment_reassignment_blockers,
    normalize_program_code,
    normalize_student_slot,
    normalize_year_level,
    registrar_can_access_student,
)


class RegistrarAssignmentTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.cursor = self.connection.cursor()
        self.cursor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
        """)

        self.cursor.executemany(
            "INSERT INTO users(user_id, role) VALUES (?, ?)",
            [
                (1, "Admin"),
                (2, "Registrar"),
                (3, "Registrar"),
                (4, "Registrar"),
                (5, "Program Chair"),
            ],
        )
        self.cursor.executemany(
            "INSERT INTO programs(program_id, program_code) VALUES (?, ?)",
            [(1, "BSCpE"), (2, "BSECE")],
        )
        self.cursor.executemany("""
            INSERT INTO students(
                student_record_id, user_id, student_id, program, year_level
            ) VALUES (?, ?, ?, ?, ?)
        """, [
            (10, 10, "S-10", "BS CpE", "2nd year"),
            (11, 11, "S-11", "BSCpE", "4th Year"),
            (12, 12, "S-12", "BSECE", "2nd Year"),
        ])
        self.cursor.executemany("""
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, status
            ) VALUES (?, ?, ?, ?, ?)
        """, [
            (100, 10, 1, "Regular", "Pending Verification"),
            (101, 11, 1, "Irregular", "Grades Released"),
            (102, 12, 1, "Regular", "For Correction"),
        ])

        ensure_registrar_assignment_table(self.cursor)
        self.cursor.executemany("""
            INSERT INTO registrar_assignments(user_id, program_id, slot)
            VALUES (?, ?, ?)
        """, [
            (2, 1, "2nd Year"),
            (3, 1, "Irregular"),
            (4, 2, "2nd Year"),
        ])
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_program_alias_and_year_level_normalization(self):
        self.assertEqual(normalize_program_code("BS CpE"), "BSCPE")
        self.assertEqual(normalize_program_code("BSCpE"), "BSCPE")
        self.assertEqual(normalize_year_level("2nd year"), "2nd Year")
        self.assertEqual(normalize_year_level("4th Year"), "4th Year")

    def test_classification_routes_to_exact_registrar_slot(self):
        allowed, _ = registrar_can_access_student(
            self.cursor, 2, 10, request_id=100
        )
        self.assertTrue(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 3, 11, request_id=101
        )
        self.assertTrue(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 2, 11, request_id=101
        )
        self.assertFalse(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 2, 12, request_id=102
        )
        self.assertFalse(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 1, 12, request_id=102
        )
        self.assertTrue(allowed)

    def test_classification_slot_mapping(self):
        self.assertEqual(
            normalize_student_slot("Regular", "1st year"), "1st Year"
        )
        self.assertEqual(
            normalize_student_slot("Irregular", "4th Year"), "Irregular"
        )
        self.assertEqual(
            normalize_student_slot("Transferee", "2nd Year"), "Transferee"
        )

    def test_unique_registrar_and_slot_constraints(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.cursor.execute("""
                INSERT INTO registrar_assignments(user_id, program_id, slot)
                VALUES (2, 1, '3rd Year')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.cursor.execute("""
                INSERT INTO registrar_assignments(user_id, program_id, slot)
                VALUES (5, 1, '2nd Year')
            """)
        self.connection.rollback()

    def test_open_request_blocks_only_its_registrar_slot(self):
        year_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        irregular_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "Irregular"
        )
        chair_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, None
        )

        self.assertTrue(any("request #100" in item for item in year_blockers))
        self.assertFalse(any("request #100" in item for item in irregular_blockers))
        self.assertTrue(any("request #100" in item for item in chair_blockers))

    def test_rejected_request_blocks_because_student_can_resubmit(self):
        self.cursor.execute(
            "UPDATE enrollment_requests SET status = 'Rejected' WHERE request_id = 100"
        )
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertTrue(any("request #100" in item for item in blockers))

    def test_completed_enrolled_transaction_does_not_block(self):
        self.cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Subjects Assigned'
            WHERE request_id = 100
        """)
        self.cursor.execute("""
            INSERT INTO enrollments(
                enrollment_id, student_record_id, academic_period_id, status
            ) VALUES (200, 10, 1, 'Enrolled')
        """)
        self.cursor.execute("""
            INSERT INTO enrollment_assessments(
                assessment_id, enrollment_id, status
            ) VALUES (300, 200, 'Released')
        """)
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertEqual(blockers, [])

    def test_draft_eaf_still_blocks_even_if_enrollment_is_enrolled(self):
        self.cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Subjects Assigned'
            WHERE request_id = 100
        """)
        self.cursor.execute("""
            INSERT INTO enrollments(
                enrollment_id, student_record_id, academic_period_id, status
            ) VALUES (200, 10, 1, 'Enrolled')
        """)
        self.cursor.execute("""
            INSERT INTO enrollment_assessments(
                assessment_id, enrollment_id, status
            ) VALUES (300, 200, 'Draft')
        """)
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertTrue(any("EAF: Draft" in item for item in blockers))


if __name__ == "__main__":
    unittest.main(verbosity=2)
