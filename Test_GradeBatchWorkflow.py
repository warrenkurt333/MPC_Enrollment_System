"""Regression tests for Registrar batch grade saving and release workflows."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_Grades as grades


class BatchGradeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:batch_grades_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_subject_id INTEGER NOT NULL UNIQUE,
                final_grade TEXT,
                is_released INTEGER NOT NULL DEFAULT 0,
                encoded_by INTEGER,
                encoded_at TEXT
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Registrar');
            INSERT INTO enrollments VALUES (400, 10, 3, 'Enrolled');
            INSERT INTO enrollment_requests VALUES (300, 10, 3, 'Subjects Assigned');
            INSERT INTO student_subjects VALUES
                (100, 10, 3, 'Enrolled'),
                (101, 10, 3, 'Enrolled'),
                (102, 10, 3, 'DROP');
        """)
        self.anchor.commit()

        def connect_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        self.connect_patch = patch.object(
            grades, "connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()
        self.addCleanup(self.connect_patch.stop)

        for target, value in [
            ("BE_Grades.set_audit_actor", None),
            ("BE_Grades._validate_registrar", True),
            ("BE_Grades.registrar_can_access_student", (True, "")),
        ]:
            mocked = patch(target, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def tearDown(self):
        self.anchor.close()

    def _save(self, grade_map):
        return grades.save_all_student_period_grades(10, 3, grade_map, 7)

    def _release(self):
        # Batch release is only valid after the request reaches Grades Encoded.
        self.anchor.execute("""
            UPDATE enrollment_requests
            SET status = 'Grades Encoded'
            WHERE student_record_id = 10 AND academic_period_id = 3
              AND status = 'Subjects Assigned'
        """)
        self.anchor.commit()
        return grades.release_all_student_period_grades(10, 3, 7)

    def _insert_grade(self, subject_id, value, released=0):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released, encoded_by)
            VALUES (?, ?, ?, 7)
        """, (subject_id, value, released))
        self.anchor.commit()

    def _grade_rows(self):
        return self.anchor.execute("""
            SELECT student_subject_id, final_grade, is_released, encoded_by
            FROM grades ORDER BY student_subject_id
        """).fetchall()

    def test_batch_save_inserts_new_grades_and_preserves_drop_blank(self):
        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})
        self.assertTrue(ok, message)
        self.assertEqual(self._grade_rows(), [
            (100, "2.50", 0, 7),
            (101, "3.00", 0, 7),
        ])
        status = self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 300"
        ).fetchone()[0]
        self.assertEqual(status, "Grades Encoded")

    def test_batch_save_updates_existing_unreleased_grade(self):
        self._insert_grade(100, "INC")
        ok, message = self._save({"100": "2.00", "101": "3.00", "102": ""})
        self.assertTrue(ok, message)
        self.assertEqual(self._grade_rows(), [
            (100, "2.00", 0, 7),
            (101, "3.00", 0, 7),
        ])

    def test_batch_save_skips_already_released_grade_when_value_is_unchanged(self):
        self._insert_grade(100, "2.50", released=1)
        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})
        self.assertTrue(ok, message)
        self.assertEqual(self._grade_rows(), [
            (100, "2.50", 1, 7),
            (101, "3.00", 0, 7),
        ])

    def test_batch_save_rejects_unauthorized_registrar(self):
        with patch("BE_Grades._validate_registrar", return_value=False):
            ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_rejects_out_of_scope_student(self):
        with patch(
            "BE_Grades.registrar_can_access_student",
            return_value=(False, "Student is outside the assigned scope.")
        ):
            ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})
        self.assertFalse(ok)
        self.assertIn("outside the assigned scope", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_requires_verified_enrollment_and_assigned_subjects(self):
        self.anchor.execute("DELETE FROM enrollment_requests")
        self.anchor.commit()
        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})
        self.assertFalse(ok)
        self.assertIn("verified enrollment", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_rejects_empty_subject_list(self):
        self.anchor.execute("DELETE FROM student_subjects")
        self.anchor.commit()
        ok, message = self._save({})
        self.assertFalse(ok)
        self.assertIn("No assigned subjects", message)

    def test_batch_save_rejects_unknown_subject_id(self):
        ok, message = self._save({
            "100": "2.50", "101": "3.00", "102": "", "999": "1.00"
        })
        self.assertFalse(ok)
        self.assertIn("unknown subject", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_requires_drop_subject_to_remain_blank(self):
        ok, message = self._save({"100": "2.50", "101": "3.00", "102": "DROP"})
        self.assertFalse(ok)
        self.assertIn("DROP subjects must remain blank", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_requires_grade_for_every_active_subject(self):
        ok, message = self._save({"100": "2.50", "102": ""})
        self.assertFalse(ok)
        self.assertIn("grade is required", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_rejects_unapproved_grade_value(self):
        ok, message = self._save({"100": "2.10", "101": "3.00", "102": ""})
        self.assertFalse(ok)
        self.assertIn("invalid or missing", message)
        self.assertEqual(self._grade_rows(), [])

    def test_batch_save_requires_individual_audit_correction_for_released_grade(self):
        self._insert_grade(100, "2.50", released=1)
        ok, message = self._save({"100": "2.00", "101": "3.00", "102": ""})
        self.assertFalse(ok)
        self.assertIn("corrected individually", message)
        self.assertEqual(self._grade_rows(), [(100, "2.50", 1, 7)])

    def test_batch_release_releases_all_active_grades_and_updates_request(self):
        self._insert_grade(100, "2.50")
        self._insert_grade(101, "3.00")
        ok, message = self._release()
        self.assertTrue(ok, message)
        self.assertEqual(self._grade_rows(), [
            (100, "2.50", 1, 7),
            (101, "3.00", 1, 7),
        ])
        status = self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 300"
        ).fetchone()[0]
        self.assertEqual(status, "Grades Released")

    def test_batch_release_rejects_unauthorized_registrar(self):
        with patch("BE_Grades._validate_registrar", return_value=False):
            ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)

    def test_batch_release_rejects_out_of_scope_student(self):
        with patch(
            "BE_Grades.registrar_can_access_student",
            return_value=(False, "Student is outside the assigned scope.")
        ):
            ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("outside the assigned scope", message)

    def test_batch_release_requires_enrollment_record(self):
        self.anchor.execute("DELETE FROM enrollments")
        self.anchor.commit()
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("No enrollment record", message)

    def test_batch_release_requires_enrolled_status_after_eaf_release(self):
        self.anchor.execute(
            "UPDATE enrollments SET status = 'For Assessment' WHERE enrollment_id = 400"
        )
        self.anchor.commit()
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("Release the student's EAF", message)

    def test_batch_release_requires_verified_grade_request(self):
        self.anchor.execute("DELETE FROM enrollment_requests")
        self.anchor.commit()
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("verified enrollment", message)

    def test_batch_release_rejects_no_assigned_subjects(self):
        self.anchor.execute("DELETE FROM student_subjects")
        self.anchor.commit()
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("No assigned subjects", message)

    def test_batch_release_rejects_all_drop_subjects(self):
        self.anchor.execute(
            "UPDATE student_subjects SET status = 'DROP'"
        )
        self.anchor.commit()
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("All assigned subjects are marked as DROP", message)

    def test_batch_release_rejects_missing_grade_for_active_subject(self):
        self._insert_grade(100, "2.50")
        ok, message = self._release()
        self.assertFalse(ok)
        self.assertIn("have no saved grade", message)
        self.assertEqual(self._grade_rows(), [(100, "2.50", 0, 7)])

    def test_batch_release_ignores_drop_subject_when_checking_missing_grades(self):
        self._insert_grade(100, "2.50")
        self._insert_grade(101, "3.00")
        ok, message = self._release()
        self.assertTrue(ok, message)
        self.assertEqual(len(self._grade_rows()), 2)
        self.assertTrue(all(row[2] == 1 for row in self._grade_rows()))


    def test_batch_save_rolls_back_grades_if_request_status_update_is_ignored(self):
        self.anchor.execute("""
            CREATE TRIGGER ignore_batch_grade_request_status
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status = 'Grades Encoded'
            BEGIN
                SELECT RAISE(IGNORE);
            END;
        """)
        self.anchor.commit()

        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})

        self.assertFalse(ok)
        self.assertIn("request changed", message.lower())
        self.assertEqual(self._grade_rows(), [])
        self.assertEqual(
            self.anchor.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Subjects Assigned",
        )

    def test_batch_save_rejects_request_already_released(self):
        self.anchor.execute("""
            UPDATE enrollment_requests SET status = 'Grades Released'
            WHERE request_id = 300
        """)
        self.anchor.commit()

        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})

        self.assertFalse(ok)
        self.assertIn("verified enrollment", message.lower())
        self.assertEqual(self._grade_rows(), [])

    def test_batch_release_rolls_back_grade_release_if_request_status_update_is_ignored(self):
        self._insert_grade(100, "2.50")
        self._insert_grade(101, "3.00")
        self.anchor.execute("""
            UPDATE enrollment_requests SET status = 'Grades Encoded'
            WHERE request_id = 300
        """)
        self.anchor.execute("""
            CREATE TRIGGER ignore_batch_grade_release_request_status
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status = 'Grades Released'
            BEGIN
                SELECT RAISE(IGNORE);
            END;
        """)
        self.anchor.commit()

        ok, message = self._release()

        self.assertFalse(ok)
        self.assertIn("request changed", message.lower())
        self.assertEqual(
            [row[2] for row in self._grade_rows()],
            [0, 0],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Grades Encoded",
        )


    def test_batch_save_rolls_back_when_grade_insert_is_ignored(self):
        self.anchor.execute("""
            CREATE TRIGGER ignore_batch_grade_insert
            BEFORE INSERT ON grades
            WHEN NEW.student_subject_id = 100
            BEGIN
                SELECT RAISE(IGNORE);
            END;
        """)
        self.anchor.commit()

        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})

        self.assertFalse(ok)
        self.assertIn("grade changed", message.lower())
        self.assertEqual(self._grade_rows(), [])
        self.assertEqual(
            self.anchor.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Subjects Assigned",
        )

    def test_batch_save_rolls_back_when_existing_grade_update_is_ignored(self):
        self._insert_grade(100, "INC")
        self.anchor.execute("""
            CREATE TRIGGER ignore_batch_grade_update
            BEFORE UPDATE OF final_grade ON grades
            WHEN OLD.student_subject_id = 100
            BEGIN
                SELECT RAISE(IGNORE);
            END;
        """)
        self.anchor.commit()

        ok, message = self._save({"100": "2.50", "101": "3.00", "102": ""})

        self.assertFalse(ok)
        self.assertIn("grade changed", message.lower())
        self.assertEqual(
            self._grade_rows(),
            [(100, "INC", 0, 7)],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Subjects Assigned",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
