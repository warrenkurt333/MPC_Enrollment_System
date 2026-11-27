import unittest

from BE_Login import validate_password_strength


class TestPasswordPolicy(unittest.TestCase):
    def test_accepts_uppercase_lowercase_and_number(self):
        self.assertEqual(validate_password_strength("SecurePass1"), (True, ""))

    def test_special_character_is_optional(self):
        self.assertEqual(validate_password_strength("SecurePass1"), (True, ""))

    def test_rejects_password_shorter_than_eight_characters(self):
        valid, message = validate_password_strength("Abc123")
        self.assertFalse(valid)
        self.assertIn("8 characters", message)

    def test_requires_uppercase_letter(self):
        valid, message = validate_password_strength("securepass1")
        self.assertFalse(valid)
        self.assertIn("uppercase", message)

    def test_requires_lowercase_letter(self):
        valid, message = validate_password_strength("SECUREPASS1")
        self.assertFalse(valid)
        self.assertIn("lowercase", message)

    def test_requires_number(self):
        valid, message = validate_password_strength("SecurePass")
        self.assertFalse(valid)
        self.assertIn("number", message)

    def test_rejects_non_string_password(self):
        valid, message = validate_password_strength(None)
        self.assertFalse(valid)
        self.assertIn("8 characters", message)


if __name__ == "__main__":
    unittest.main()
