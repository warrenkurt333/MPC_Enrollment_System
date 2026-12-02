import unittest

from BE_Email import is_mpc_email, normalize_mpc_email
from BE_AddStudent import add_student
from BE_Student import _validate_student_details
from BE_UserManagement import create_staff_account, update_staff_account


class MPCEmailPolicyTests(unittest.TestCase):
    def test_accepts_official_domain_case_insensitively(self):
        self.assertTrue(is_mpc_email("student@mpc.edu.ph"))
        self.assertEqual(normalize_mpc_email("  STUDENT@MPC.EDU.PH  "), "student@mpc.edu.ph")

    def test_rejects_other_domains_and_malformed_addresses(self):
        for email in ("student@gmail.com", "student@mpc.edu.ph.example.com",
                      "student@notmpc.edu.ph", "student@mpc.edu", "student mpc.edu.ph", "", None):
            with self.subTest(email=email):
                self.assertFalse(is_mpc_email(email))
                self.assertIsNone(normalize_mpc_email(email))

    def test_student_creation_rejects_non_mpc_email_before_database_access(self):
        ok, message = add_student(1, "TEST-001", "Test Student", "student@example.com",
                                  "BSCpE", "1st Year", "StrongPass2026")
        self.assertFalse(ok)
        self.assertIn("@mpc.edu.ph", message)

    def test_student_update_validation_normalizes_official_email(self):
        ok, message, normalized = _validate_student_details(
            "Test Student", "  STUDENT@MPC.EDU.PH ", "BSCpE", "1st Year")
        self.assertTrue(ok, message)
        self.assertEqual(normalized[1], "student@mpc.edu.ph")

    def test_student_update_rejects_non_mpc_email(self):
        ok, message, normalized = _validate_student_details(
            "Test Student", "student@example.com", "BSCpE", "1st Year")
        self.assertFalse(ok)
        self.assertIsNone(normalized)
        self.assertIn("@mpc.edu.ph", message)

    def test_staff_create_and_update_reject_non_mpc_email_before_database_access(self):
        created, create_message = create_staff_account(
            1, "Test Registrar", "registrar@example.com", "StrongPass2026",
            "Registrar", "BSCpE", "1st Year")
        updated, update_message = update_staff_account(
            1, 2, "Registrar", "Test Registrar", "registrar@example.com",
            "BSCpE", "1st Year")
        self.assertFalse(created)
        self.assertFalse(updated)
        self.assertIn("@mpc.edu.ph", create_message)
        self.assertIn("@mpc.edu.ph", update_message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
