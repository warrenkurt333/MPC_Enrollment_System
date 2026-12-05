"""Property-based tests for creating and updating EAF Draft assessments.

These tests use an isolated shared in-memory SQLite database. They do not touch
the application's real database.
"""

import sqlite3
import unittest
from decimal import Decimal
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

import BE_EAF as eaf


@st.composite
def fee_scenarios(draw):
    entries = draw(
        st.lists(
            st.tuples(
                st.sampled_from(eaf.FEE_CATEGORIES),
                st.integers(min_value=1, max_value=100_000),
            ),
            min_size=1,
            max_size=5,
        )
    )
    total_cents = sum(amount for _category, amount in entries)
    upon_cents = draw(st.integers(min_value=0, max_value=total_cents))
    return entries, upon_cents


def as_money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


class HypothesisEAFDraftTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:hypothesis_eaf_draft_{id(self)}?mode=memory&cache=shared"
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
        self.audit_patch = patch.object(eaf, "set_audit_actor", return_value=None)
        self.access_patch = patch.object(
            eaf, "registrar_can_access_student", return_value=(True, "")
        )
        self.connect_patch.start()
        self.audit_patch.start()
        self.access_patch.start()

        connection = connect_test_db()
        cursor = connection.cursor()
        eaf._ensure_eaf_tables(cursor)
        eaf._ensure_request_tables(cursor)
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
        connection.commit()
        connection.close()

    def tearDown(self):
        self.access_patch.stop()
        self.audit_patch.stop()
        self.connect_patch.stop()
        self.anchor.close()

    def _connection(self):
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _fee_items(self, entries):
        return [
            {
                "category": category,
                "description": f"Generated {category}",
                "amount": as_money(cents),
            }
            for category, cents in entries
        ]

    @settings(max_examples=40, deadline=None)
    @given(scenario=fee_scenarios())
    def test_generated_fees_create_draft_with_correct_totals(self, scenario):
        entries, upon_cents = scenario
        connection = self._connection()
        connection.execute(
            "DELETE FROM enrollment_assessments WHERE enrollment_id = 30"
        )
        connection.commit()
        connection.close()

        saved, result = eaf.save_eaf_draft(
            1, 30, self._fee_items(entries), as_money(upon_cents)
        )
        self.assertTrue(saved, result)

        expected_total = Decimal(as_money(sum(c for _category, c in entries)))
        expected_upon = Decimal(as_money(upon_cents))
        expected_balance = expected_total - expected_upon
        self.assertEqual(result["total_assessment"], expected_total)
        self.assertEqual(result["upon_enrollment"], expected_upon)
        self.assertEqual(result["balance_payable"], expected_balance)
        self.assertEqual(result["status"], "Draft")

        connection = self._connection()
        assessment = connection.execute(
            "SELECT status, upon_enrollment, balance_payable "
            "FROM enrollment_assessments WHERE enrollment_id = 30"
        ).fetchone()
        saved_items = connection.execute(
            "SELECT fee_category, description, amount, display_order "
            "FROM enrollment_assessment_items WHERE assessment_id = ? "
            "ORDER BY display_order",
            (result["assessment_id"],),
        ).fetchall()
        connection.close()

        self.assertEqual(assessment[0], "Draft")
        self.assertEqual(Decimal(str(assessment[1])).quantize(Decimal("0.01")), expected_upon)
        self.assertEqual(Decimal(str(assessment[2])).quantize(Decimal("0.01")), expected_balance)
        self.assertEqual(len(saved_items), len(entries))
        self.assertEqual(
            [row[0] for row in saved_items],
            [category for category, _cents in entries],
        )
        self.assertEqual(
            [row[3] for row in saved_items],
            list(range(len(entries))),
        )
        db_total = sum((Decimal(str(row[2])) for row in saved_items), Decimal("0"))
        self.assertEqual(db_total.quantize(Decimal("0.01")), expected_total)

    @settings(max_examples=40, deadline=None)
    @given(scenario=fee_scenarios())
    def test_generated_fees_replace_existing_draft_items_on_update(self, scenario):
        entries, upon_cents = scenario
        initial_saved, initial_result = eaf.save_eaf_draft(
            1,
            30,
            [{"category": "Tuition Fee", "description": "Initial", "amount": "999.99"}],
            "100.00",
        )
        self.assertTrue(initial_saved, initial_result)

        saved, result = eaf.save_eaf_draft(
            1, 30, self._fee_items(entries), as_money(upon_cents)
        )
        self.assertTrue(saved, result)
        self.assertEqual(result["assessment_id"], initial_result["assessment_id"])

        expected_total = Decimal(as_money(sum(c for _category, c in entries)))
        expected_upon = Decimal(as_money(upon_cents))
        self.assertEqual(result["total_assessment"], expected_total)
        self.assertEqual(result["balance_payable"], expected_total - expected_upon)

        connection = self._connection()
        rows = connection.execute(
            "SELECT fee_category, description, amount, display_order "
            "FROM enrollment_assessment_items WHERE assessment_id = ? "
            "ORDER BY display_order",
            (result["assessment_id"],),
        ).fetchall()
        connection.close()

        self.assertEqual(len(rows), len(entries))
        self.assertEqual(
            [(row[0], row[1]) for row in rows],
            [(category, f"Generated {category}") for category, _cents in entries],
        )
        db_total = sum((Decimal(str(row[2])) for row in rows), Decimal("0"))
        self.assertEqual(db_total.quantize(Decimal("0.01")), expected_total)


if __name__ == "__main__":
    unittest.main()
