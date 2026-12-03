"""Regression tests for document workflows and student account lifecycle."""
import os
import tempfile
import unittest

import DB_login
from BE_AccountLifecycle import (
    set_account_status,
    set_student_academic_status,
)
from BE_Login import login_user
from BE_EnrollmentRequests import (
    set_enrollment_control,
    submit_student_enrollment_request,
)
from BE_StudentDocuments import (
    create_document_requirement,
    submit_student_document,
    review_student_document,
    get_student_document_history,
    get_document_storage_path,
    get_student_document_requirements,
)


class DocumentLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_database_path = DB_login.DATABASE_PATH
        self.old_storage = os.environ.get("MPES_DOCUMENT_STORAGE_DIR")
        DB_login.DATABASE_PATH = os.path.join(self.temp.name, "Enrollment.db")
        os.environ["MPES_DOCUMENT_STORAGE_DIR"] = os.path.join(self.temp.name, "documents")
        DB_login.create_tables()

        connection = DB_login.connect_db()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Test Admin", "admin@mpc.edu.ph", "test", "Admin")
        )
        self.admin_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Test Student", "student@mpc.edu.ph", "test", "Student")
        )
        self.student_user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Test Registrar", "registrar@mpc.edu.ph", "test", "Registrar")
        )
        self.registrar_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES (?,?,?,?)",
            (self.student_user_id, "TEST-001", "BS CpE", "1st Year")
        )
        self.student_record_id = cursor.lastrowid
        cursor.execute("SELECT program_id FROM programs WHERE program_code='BSCpE'")
        program_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO registrar_assignments(user_id,program_id,slot) VALUES (?,?,?)",
            (self.registrar_id, program_id, "1st Year")
        )
        cursor.execute("SELECT academic_period_id FROM academic_periods LIMIT 1")
        self.period_id = cursor.fetchone()[0]
        connection.commit()
        connection.close()

        ok, self.requirement_id = create_document_requirement(
            self.admin_id, "FORM-137", "Form 137",
            program_code="BSCpE", year_level="1st Year",
            academic_period_id=self.period_id
        )
        self.assertTrue(ok, self.requirement_id)

    def tearDown(self):
        DB_login.DATABASE_PATH = self.old_database_path
        if self.old_storage is None:
            os.environ.pop("MPES_DOCUMENT_STORAGE_DIR", None)
        else:
            os.environ["MPES_DOCUMENT_STORAGE_DIR"] = self.old_storage
        self.temp.cleanup()

    def _make_pdf(self, name):
        path = os.path.join(self.temp.name, name)
        with open(path, "wb") as output:
            output.write(b"%PDF-1.4\nTest document\n%%EOF")
        return path


    def test_legacy_program_spacing_still_matches_document_requirements(self):
        ok, rows = get_student_document_requirements(
            self.student_user_id, self.period_id
        )
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], [self.requirement_id])

        document_path = self._make_pdf("legacy-program.pdf")
        ok, document_id = submit_student_document(
            self.student_user_id, self.requirement_id,
            self.period_id, document_path
        )
        self.assertTrue(ok, document_id)

    def test_document_version_history_and_registrar_review(self):
        ok, document_id = submit_student_document(
            self.student_user_id, self.requirement_id,
            self.period_id, self._make_pdf("first.pdf")
        )
        self.assertTrue(ok, document_id)

        ok, result = review_student_document(
            self.registrar_id, document_id, "For Correction",
            "Please submit a clearer copy."
        )
        self.assertTrue(ok, result)

        ok, replacement_id = submit_student_document(
            self.student_user_id, self.requirement_id,
            self.period_id, self._make_pdf("replacement.pdf")
        )
        self.assertTrue(ok, replacement_id)
        self.assertNotEqual(document_id, replacement_id)

        ok, history = get_student_document_history(
            self.student_user_id, document_id
        )
        self.assertTrue(ok, history)
        self.assertEqual(history[-1][0], "For Correction")
        self.assertEqual(history[-1][1], "Please submit a clearer copy.")

        ok, path = get_document_storage_path(self.registrar_id, replacement_id)
        self.assertTrue(ok, path)
        self.assertTrue(os.path.isfile(path))

    def test_other_student_cannot_access_document_file(self):
        ok, document_id = submit_student_document(
            self.student_user_id, self.requirement_id,
            self.period_id, self._make_pdf("private.pdf")
        )
        self.assertTrue(ok, document_id)

        connection = DB_login.connect_db()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Other Student", "other@mpc.edu.ph", "test", "Student")
        )
        other_user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES (?,?,?,?)",
            (other_user_id, "TEST-002", "BS CpE", "1st Year")
        )
        connection.commit()
        connection.close()

        ok, message = get_document_storage_path(other_user_id, document_id)
        self.assertFalse(ok)

    def test_required_documents_block_enrollment_until_verified(self):
        ok, message = set_enrollment_control(
            self.admin_id, True, self.period_id, ["1st Year"]
        )
        self.assertTrue(ok, message)

        ok, message = submit_student_enrollment_request(
            self.student_user_id, "1st Year", []
        )
        self.assertFalse(ok)
        self.assertIn("required documents", str(message).lower())

    def test_account_and_academic_status_are_separate(self):
        ok, message = set_student_academic_status(
            self.admin_id, self.student_user_id, "Graduated"
        )
        self.assertTrue(ok, message)
        ok, message = set_account_status(
            self.admin_id, self.student_user_id, "Inactive"
        )
        self.assertTrue(ok, message)

        connection = DB_login.connect_db()
        row = connection.execute("""
            SELECT u.account_status, st.academic_status
            FROM users u JOIN students st ON st.user_id=u.user_id
            WHERE u.user_id=?
        """, (self.student_user_id,)).fetchone()
        connection.close()
        self.assertEqual(row, ("Inactive", "Graduated"))

        ok, message = login_user("student@mpc.edu.ph", "any-password")
        self.assertFalse(ok)
        self.assertIn("inactive", str(message).lower())


if __name__ == "__main__":
    unittest.main()
