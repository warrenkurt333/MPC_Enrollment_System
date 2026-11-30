"""Regression tests for critical relational data-integrity controls."""
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import DB_login
from BE_ProgramChairSections import _ensure_section_tables
from BE_StudentSubjectApproval import _ensure_subject_approval_tables


class CriticalDataIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.patch = patch.object(DB_login, "DATABASE_PATH", self.db_path)
        self.patch.start()
        DB_login.create_tables()
        self.connection = DB_login.connect_db()
        self.cursor = self.connection.cursor()
        _ensure_section_tables(self.cursor)
        _ensure_subject_approval_tables(self.cursor)
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Test Admin","integrity.admin@example.test","hash","Admin"))
        self.admin_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Test Student","integrity.student@example.test","hash","Student"))
        user_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES(?,?,?,?)",
            (user_id,"INTEGRITY-001","BSCpE","1st Year"))
        self.student_id = self.cursor.lastrowid
        self.program_ids = {code: pid for pid,code in self.cursor.execute(
            "SELECT program_id,program_code FROM programs")}
        self.period_id = self.cursor.execute(
            "SELECT academic_period_id FROM academic_periods LIMIT 1").fetchone()[0]
        self.cursor.execute(
            "INSERT INTO subjects(subject_code,subject_title,units) VALUES(?,?,?)",
            ("INT101","Integrity Test",3))
        subject_id = self.cursor.lastrowid
        self.cursor.execute(
            """INSERT INTO curriculum_subjects(program_id,subject_id,year_level,semester)
               VALUES(?,?,?,?)""",
            (self.program_ids["BSCpE"],subject_id,"1st Year","First Semester"))
        self.curriculum_subject_id = self.cursor.lastrowid
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.patch.stop()
        self.temp_dir.cleanup()

    def test_subject_approval_schema_declares_foreign_keys(self):
        header_fks = {
            row[3] for row in self.cursor.execute(
                "PRAGMA foreign_key_list(enrollment_subject_approvals)"
            )
        }
        item_fks = {
            row[3] for row in self.cursor.execute(
                "PRAGMA foreign_key_list(enrollment_subject_approval_items)"
            )
        }
        self.assertTrue({"enrollment_id", "sent_by", "section_id"}.issubset(header_fks))
        self.assertTrue({
            "approval_id", "student_subject_id", "curriculum_subject_id"
        }.issubset(item_fks))

    def test_student_program_must_reference_existing_program(self):
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Second Student","integrity.second@example.test","hash","Student"))
        second_student_user_id = self.cursor.lastrowid
        with self.assertRaisesRegex(sqlite3.IntegrityError,"existing program"):
            self.cursor.execute(
                "INSERT INTO students(user_id,student_id,program,year_level) VALUES(?,?,?,?)",
                (second_student_user_id,"BAD-PROGRAM","NOT-A-PROGRAM","1st Year"))

    def test_duplicate_student_subject_for_same_period_is_rejected(self):
        values=(self.student_id,self.curriculum_subject_id,self.period_id)
        self.cursor.execute(
            """INSERT INTO student_subjects(student_record_id,curriculum_subject_id,academic_period_id)
               VALUES(?,?,?)""",values)
        self.connection.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"already assigned"):
            self.cursor.execute(
                """INSERT INTO student_subjects(student_record_id,curriculum_subject_id,academic_period_id)
                   VALUES(?,?,?)""",values)

    def test_section_must_match_student_program_and_period(self):
        self.cursor.execute(
            """INSERT INTO program_sections(program_id,academic_period_id,year_level,section_name,created_by)
               VALUES(?,?,?,?,?)""",
            (self.program_ids["BSECE"],self.period_id,"1st Year","1-1",self.admin_id))
        section_id=self.cursor.lastrowid
        self.connection.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"must match"):
            self.cursor.execute(
                """INSERT INTO student_section_assignments(section_id,student_record_id,academic_period_id)
                   VALUES(?,?,?)""",(section_id,self.student_id,self.period_id))

    def test_approval_item_rejects_missing_subject_reference(self):
        self.cursor.execute(
            "INSERT INTO enrollments(student_record_id,academic_period_id,status) VALUES(?,?,?)",
            (self.student_id,self.period_id,"For Assessment"))
        enrollment_id=self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO enrollment_subject_approvals(enrollment_id,status,sent_by) VALUES(?,?,?)",
            (enrollment_id,"Pending",self.admin_id))
        approval_id=self.cursor.lastrowid
        self.connection.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"unknown approval or subject"):
            self.cursor.execute(
                """INSERT INTO enrollment_subject_approval_items
                   (approval_id,student_subject_id,curriculum_subject_id,subject_code,subject_title)
                   VALUES(?,?,?,?,?)""",
                (approval_id,999999,self.curriculum_subject_id,"BAD","Missing"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
