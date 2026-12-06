"""Regression coverage for EAF release status transitions."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EAF as eaf


class EAFReleaseStatusTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:eaf_release_status_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute("PRAGMA foreign_keys = ON")
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                status TEXT
            );
            INSERT INTO users (user_id, role) VALUES (1, 'Admin');
            INSERT INTO students VALUES (10, 1);
            INSERT INTO academic_periods VALUES (20);
            INSERT INTO programs VALUES (1);
            INSERT INTO curriculum_subjects VALUES (70);
            INSERT INTO enrollments VALUES (30, 10, 20, 'For Assessment');
            INSERT INTO student_subjects VALUES (40, 'For Assessment');
        """)
        self.anchor.commit()

        def connect_test_db(*args, **kwargs):
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        self.connect_patch = patch.object(
            eaf, "connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()

        connection = connect_test_db()
        cursor = connection.cursor()
        eaf._ensure_eaf_tables(cursor)
        eaf._ensure_request_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_assessments
                (assessment_id, enrollment_id, status, created_by)
            VALUES (50, 30, 'Draft', 1)
        """)
        cursor.execute("""
            INSERT INTO enrollment_assessment_items
                (assessment_id, fee_category, description, amount, display_order)
            VALUES (50, 'Tuition Fee', 'Tuition', 1000, 0)
        """)
        cursor.execute("""
            INSERT INTO enrollment_subject_approvals
                (approval_id, enrollment_id, status, sent_by)
            VALUES (60, 30, 'Submitted', 1)
        """)
        cursor.execute("""
            INSERT INTO enrollment_subject_approval_items
                (approval_id, student_subject_id, curriculum_subject_id,
                 subject_code, subject_title, decision)
            VALUES (60, 40, 70, 'TEST101', 'Test Subject', 'Accepted')
        """)
        cursor.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, status)
            VALUES (80, 10, 20, 'Regular', 'Pending Verification')
        """)
        for status in (
            'Pending Grades',
            'Previous Grades Encoded',
            'Program Chair Verified',
            'Subjects Assigned',
            'Grades Encoded',
        ):
            cursor.execute(
                "UPDATE enrollment_requests SET status = ? WHERE request_id = 80",
                (status,),
            )
        cursor.execute("""
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title, previous_grade)
            VALUES (80, 'PREV101', 'Previous Subject', '2.00')
        """)
        connection.commit()
        connection.close()

    def tearDown(self):
        self.connect_patch.stop()
        self.anchor.close()

    def test_eaf_draft_rejects_upon_enrollment_above_total_assessment(self):
        with patch.object(
            eaf, "registrar_can_access_student", return_value=(True, "")
        ):
            saved, message = eaf.save_eaf_draft(
                1,
                30,
                [{
                    "category": "Tuition Fee",
                    "description": "Tuition",
                    "amount": "100.00",
                }],
                upon_enrollment="100.01",
            )

        self.assertFalse(saved)
        self.assertIn("cannot exceed the total assessment", message)
        connection = sqlite3.connect(self.db_uri, uri=True)
        assessment = connection.execute(
            "SELECT upon_enrollment, balance_payable "
            "FROM enrollment_assessments WHERE assessment_id = 50"
        ).fetchone()
        item_count = connection.execute(
            "SELECT COUNT(*) FROM enrollment_assessment_items "
            "WHERE assessment_id = 50"
        ).fetchone()[0]
        existing_item = connection.execute(
            "SELECT amount FROM enrollment_assessment_items "
            "WHERE assessment_id = 50"
        ).fetchone()
        connection.close()
        self.assertEqual(assessment, (0.0, 0.0))
        # A rejected draft update must preserve the previously saved fee items.
        self.assertEqual(item_count, 1)
        self.assertEqual(existing_item, (1000.0,))

    def test_invalid_enrollment_and_request_status_transitions_are_rejected(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE enrollments SET status = 'Pending' WHERE enrollment_id = 30"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE enrollment_requests SET status = 'Pending Verification' "
                "WHERE request_id = 80"
            )
        connection.close()

    def test_eaf_draft_can_be_saved_while_request_is_subjects_assigned(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute(
            "DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition"
        )
        connection.execute(
            "UPDATE enrollment_requests SET status = 'Subjects Assigned' "
            "WHERE request_id = 80"
        )
        connection.commit()
        connection.close()

        with patch.object(
            eaf, "registrar_can_access_student", return_value=(True, "")
        ):
            saved, result = eaf.save_eaf_draft(
                1, 30,
                [{
                    "category": "Tuition Fee",
                    "description": "Tuition",
                    "amount": "1000.00",
                }],
                upon_enrollment="500.00",
            )

        self.assertTrue(saved, result)
        self.assertEqual(result["status"], "Draft")

    def test_eaf_release_completes_subjects_assigned_request_automatically(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute(
            "DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition"
        )
        connection.execute(
            "UPDATE enrollment_requests SET status = 'Subjects Assigned' "
            "WHERE request_id = 80"
        )
        connection.commit()
        connection.close()

        released, result = eaf.release_eaf(1, 30)
        self.assertTrue(released, result)

        connection = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 80"
            ).fetchone()[0],
            "Grades Released",
        )
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_assessments WHERE assessment_id = 50"
            ).fetchone()[0],
            "Released",
        )
        connection.close()

    def test_eaf_release_requires_at_least_one_fee_item(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute(
            "DELETE FROM enrollment_assessment_items WHERE assessment_id = 50"
        )
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("at least one valid EAF fee item", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 80"
            ).fetchone()[0],
            "Grades Encoded",
        )
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_assessments WHERE assessment_id = 50"
            ).fetchone()[0],
            "Draft",
        )
        connection.close()

    def test_eaf_release_rolls_back_all_changes_if_enrollment_update_fails(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            CREATE TRIGGER reject_enrollment_finalization
            BEFORE UPDATE OF status ON enrollments
            WHEN NEW.status = 'Enrolled'
            BEGIN
                SELECT RAISE(ABORT, 'simulated enrollment finalization failure');
            END
        """)
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("simulated enrollment finalization failure", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollments WHERE enrollment_id = 30"
            ).fetchone()[0],
            "For Assessment",
        )
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_assessments WHERE assessment_id = 50"
            ).fetchone()[0],
            "Draft",
        )
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 80"
            ).fetchone()[0],
            "Grades Encoded",
        )
        self.assertEqual(
            connection.execute(
                "SELECT previous_grade_released FROM enrollment_request_subjects "
                "WHERE request_id = 80"
            ).fetchone()[0],
            0,
        )
        connection.close()

    def test_duplicate_eaf_for_one_enrollment_is_blocked_by_database(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO enrollment_assessments
                    (enrollment_id, status, created_by)
                VALUES (30, 'Draft', 1)
            """)
        connection.close()

    def test_eaf_release_advances_grades_encoded_request_and_releases_history(self):
        released, result = eaf.release_eaf(1, 30)
        self.assertTrue(released, result)

        connection = sqlite3.connect(self.db_uri, uri=True)
        enrollment_status = connection.execute(
            "SELECT status FROM enrollments WHERE enrollment_id = 30"
        ).fetchone()[0]
        assessment_status = connection.execute(
            "SELECT status FROM enrollment_assessments WHERE assessment_id = 50"
        ).fetchone()[0]
        request_status = connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 80"
        ).fetchone()[0]
        previous_grade_released = connection.execute(
            "SELECT previous_grade_released FROM enrollment_request_subjects "
            "WHERE request_id = 80"
        ).fetchone()[0]
        connection.close()

        self.assertEqual(enrollment_status, "Enrolled")
        self.assertEqual(assessment_status, "Released")
        self.assertEqual(request_status, "Grades Released")
        self.assertEqual(previous_grade_released, 1)

    def test_inactive_admin_cannot_view_eaf_details(self):
        self.anchor.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
        )
        self.anchor.commit()

        ok, message = eaf.get_eaf_details(1, 30)
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

    def test_inactive_student_cannot_read_released_eafs(self):
        self.anchor.execute(
            "INSERT INTO users(user_id, role, account_status) VALUES (2, 'Student', 'Inactive')"
        )
        self.anchor.execute(
            "INSERT INTO students(student_record_id, user_id) VALUES (11, 2)"
        )
        self.anchor.commit()

        ok, message = eaf.get_student_recent_released_eafs(2)
        self.assertFalse(ok)
        self.assertIn("inactive", message.lower())

        ok, message = eaf.get_student_released_eaf(2)
        self.assertFalse(ok)
        self.assertIn("inactive", message.lower())


    def test_eaf_draft_rejects_invalid_fee_item_shapes_and_amounts(self):
        invalid_items = [
            [{"category": "Unknown Fee", "description": "Other", "amount": "10"}],
            [{"category": "Tuition Fee", "description": "Tuition", "amount": "not-money"}],
            [None],
        ]
        for items in invalid_items:
            with self.subTest(items=items):
                saved, message = eaf.save_eaf_draft(1, 30, items)
                self.assertFalse(saved)
                self.assertTrue(message)

    def test_eaf_draft_rejects_missing_linked_request_and_missing_accepted_subjects(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DELETE FROM enrollment_requests WHERE request_id=80")
        connection.commit()
        connection.close()
        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            saved, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(saved)
        self.assertIn("no linked enrollment request", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, student_type, status)
            VALUES (81, 10, 20, 'Regular', 'Pending Verification')
        """)
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
        connection.execute(
            "UPDATE enrollment_requests SET status='Grades Encoded' WHERE request_id=81"
        )
        connection.execute(
            "UPDATE enrollment_subject_approval_items SET decision='Pending' WHERE approval_id=60"
        )
        connection.commit()
        connection.close()
        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            saved, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(saved)
        self.assertIn("no accepted subjects", message)

    def test_eaf_draft_cannot_modify_a_released_assessment(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute(
            "UPDATE enrollment_assessments SET status='Released' WHERE assessment_id=50"
        )
        connection.commit()
        connection.close()

        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            saved, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(saved)
        self.assertIn("already been released", message)

    def test_eaf_release_rejects_missing_or_rejected_linked_request(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DELETE FROM enrollment_requests WHERE request_id=80")
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("linked enrollment request could not be found", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
        connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, student_type, status)
            VALUES (82, 10, 20, 'Regular', 'Pending Verification')
        """)
        connection.execute(
            "UPDATE enrollment_requests SET status='Rejected' WHERE request_id=82"
        )
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("Rejected or Abandoned", message)

    def test_eaf_release_rejects_when_no_accepted_subjects_remain(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute(
            "UPDATE enrollment_subject_approval_items SET decision='Rejected' WHERE approval_id=60"
        )
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("No student-approved subjects", message)

    def test_eaf_release_rolls_back_when_assessment_status_update_is_ignored(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            CREATE TRIGGER ignore_assessment_release
            BEFORE UPDATE OF status ON enrollment_assessments
            WHEN NEW.status='Released'
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        connection.commit()
        connection.close()

        released, message = eaf.release_eaf(1, 30)
        self.assertFalse(released)
        self.assertIn("EAF release could not be confirmed", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(
            connection.execute(
                "SELECT status FROM enrollments WHERE enrollment_id=30"
            ).fetchone()[0],
            "For Assessment",
        )
        connection.close()


    def test_eaf_draft_rejects_unauthorized_missing_and_non_assessment_enrollments(self):
        with patch.object(eaf, "_authorized_registrar", return_value=False):
            ok, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            ok, message = eaf.save_eaf_draft(
                1, 999, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(ok)
        self.assertIn("Enrollment record not found", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_status_transition")
        connection.execute(
            "UPDATE enrollments SET status='Enrolled' WHERE enrollment_id=30"
        )
        connection.commit()
        connection.close()
        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            ok, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(ok)
        self.assertIn("For Assessment", message)

    def test_eaf_draft_returns_database_error_for_failed_item_write(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            CREATE TRIGGER fail_eaf_item_insert
            BEFORE INSERT ON enrollment_assessment_items
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        connection.commit()
        connection.close()

        with patch.object(eaf, "registrar_can_access_student", return_value=(True, "")):
            ok, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_eaf_release_rejects_unauthorized_missing_assessment_and_wrong_status(self):
        with patch.object(eaf, "_authorized_registrar", return_value=False):
            ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DELETE FROM enrollment_assessments WHERE assessment_id=50")
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("Save the EAF assessment", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            INSERT INTO enrollment_assessments
                (assessment_id, enrollment_id, status, created_by)
            VALUES (50, 30, 'Released', 1)
        """)
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("Only a saved Draft EAF", message)

    def test_eaf_release_rejects_access_denied_and_request_not_ready(self):
        with patch.object(eaf, "registrar_can_access_student", return_value=(False, "No access")):
            ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertEqual(message, "No access")

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
        connection.execute(
            "UPDATE enrollment_requests SET status='Pending Grades' WHERE request_id=80"
        )
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("must be Subjects Assigned or Grades Encoded", message)

    def test_eaf_release_handles_zero_rowcount_for_enrollment_and_request_updates(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("""
            CREATE TRIGGER ignore_enrollment_finalization
            BEFORE UPDATE OF status ON enrollments
            WHEN NEW.status='Enrolled'
            BEGIN SELECT RAISE(IGNORE); END
        """)
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("Enrollment status could not be updated", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER ignore_enrollment_finalization")
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
        connection.execute(
            "UPDATE enrollment_requests SET status='Subjects Assigned' WHERE request_id=80"
        )
        connection.execute("""
            CREATE TRIGGER ignore_request_grades_encoded
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status='Grades Encoded'
            BEGIN SELECT RAISE(IGNORE); END
        """)
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("Linked enrollment request could not enter Grades Encoded", message)

    def test_eaf_release_handles_final_request_rowcount_and_student_classification_update(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
        connection.execute("""
            CREATE TRIGGER ignore_request_grades_released
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status='Grades Released'
            BEGIN SELECT RAISE(IGNORE); END
        """)
        connection.commit()
        connection.close()
        ok, message = eaf.release_eaf(1, 30)
        self.assertFalse(ok)
        self.assertIn("could not be marked as completed", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("DROP TRIGGER ignore_request_grades_released")
        connection.execute("ALTER TABLE students ADD COLUMN year_level TEXT")
        connection.execute(
            "UPDATE enrollment_requests SET student_classification='1st Year' WHERE request_id=80"
        )
        connection.commit()
        connection.close()
        ok, result = eaf.release_eaf(1, 30)
        self.assertTrue(ok, result)
        connection = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(
            connection.execute(
                "SELECT year_level FROM students WHERE student_record_id=10"
            ).fetchone()[0],
            "1st Year",
        )
        connection.close()


    def test_eaf_draft_rejects_registrar_without_student_slot_access(self):
        with patch.object(
            eaf, "registrar_can_access_student",
            return_value=(False, "Registrar is not assigned to this student."),
        ):
            ok, message = eaf.save_eaf_draft(
                1, 30, [{"category": "Tuition Fee", "amount": "100"}]
            )
        self.assertFalse(ok)
        self.assertIn("not assigned to this student", message)

    def test_eaf_release_rejects_student_classification_update_race(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("ALTER TABLE students ADD COLUMN year_level TEXT")
        connection.execute(
            "UPDATE enrollment_requests SET student_classification='1st Year' WHERE request_id=80"
        )
        connection.execute("""
            CREATE TRIGGER ignore_student_year_level_update
            BEFORE UPDATE OF year_level ON students
            WHEN NEW.year_level='1st Year'
            BEGIN SELECT RAISE(IGNORE); END
        """)
        connection.commit()
        connection.close()

        ok, message = eaf.release_eaf(1, 30)

        self.assertFalse(ok)
        self.assertIn("Student classification could not be updated", message)


if __name__ == "__main__":
    unittest.main()
