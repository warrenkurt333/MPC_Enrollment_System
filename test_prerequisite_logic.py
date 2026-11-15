
import sqlite3
from decimal import Decimal, InvalidOperation


def is_passing_grade(value):
    try:
        grade = Decimal(str(value).strip())

        if not grade.is_finite():
            return False

        return Decimal("1.00") <= grade <= Decimal("3.00")

    except (InvalidOperation, ValueError, TypeError):
        return False


def check_multiple_prerequisites(prerequisite_grades):
    """
    All prerequisites must have at least one
    released passing grade.
    """
    for grades in prerequisite_grades:
        passed = any(
            is_passing_grade(grade)
            for grade in grades
        )

        if not passed:
            return False

    return True


def run_tests():
    test_cases = [
        {
            "name": "Both prerequisites passed",
            "grades": [
                ["2.00"],
                ["3.00"]
            ],
            "expected": True
        },
        {
            "name": "Only one prerequisite passed",
            "grades": [
                ["2.00"],
                ["5.00"]
            ],
            "expected": False
        },
        {
            "name": "Neither prerequisite passed",
            "grades": [
                ["5.00"],
                ["4.00"]
            ],
            "expected": False
        },
        {
            "name": "One prerequisite has no released grade",
            "grades": [
                ["2.00"],
                []
            ],
            "expected": False
        },
        {
            "name": "Both prerequisites have multiple grade records",
            "grades": [
                ["5.00", "2.50"],
                ["4.00", "3.00"]
            ],
            "expected": True
        }
    ]

    print("MULTIPLE PREREQUISITE TESTS")
    print("-" * 45)

    for test in test_cases:
        actual = check_multiple_prerequisites(
            test["grades"]
        )

        status = (
            "PASS"
            if actual == test["expected"]
            else "FAIL"
        )

        print(f'{status}: {test["name"]}')
        print(f'Expected: {test["expected"]}')
        print(f'Actual:   {actual}')
        print("-" * 45)


if __name__ == "__main__":
    run_tests()
