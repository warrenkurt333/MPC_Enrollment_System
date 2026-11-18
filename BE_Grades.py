import re
from decimal import Decimal, InvalidOperation
from DB_login import connect_db


def get_student_subjects(student_record_id, academic_period_id=None):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        query = """
            SELECT
                ss.student_subject_id,
                ss.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                ss.instructor_name,
                ss.status,
                g.final_grade,
                g.is_released
            FROM student_subjects ss
            JOIN curriculum_subjects cs
                ON ss.curriculum_subject_id = cs.curriculum_subject_id
            JOIN subjects s
                ON cs.subject_id = s.subject_id
            LEFT JOIN grades g
                ON ss.student_subject_id = g.student_subject_id
            WHERE ss.student_record_id = ?
        """

        parameters = [student_record_id]

        if academic_period_id is not None:
            query += " AND ss.academic_period_id = ?"
            parameters.append(academic_period_id)

        query += """
            ORDER BY
                CASE cs.year_level
                    WHEN 'First Year' THEN 1
                    WHEN 'Second Year' THEN 2
                    WHEN 'Third Year' THEN 3
                    WHEN 'Fourth Year' THEN 4
                    ELSE 5
                END,
                CASE cs.semester
                    WHEN 'First Semester' THEN 1
                    WHEN 'Second Semester' THEN 2
                    WHEN 'Mid-Year Term' THEN 3
                    WHEN 'Summer' THEN 3
                    ELSE 4
                END,
                cs.display_order
        """

        cursor.execute(query, parameters)

        return cursor.fetchall()

    except Exception as error:
        print("Error retrieving student subjects:", error)
        return []

    finally:
        connection.close()


def assign_semester_subjects(
    student_record_id,
    academic_period_id,
    year_level,
    semester
):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT students.program
            FROM students
            WHERE student_record_id = ?
        """, (student_record_id,))

        student = cursor.fetchone()

        if student is None:
            return False, "Student not found."

        program_code = student[0]

        cursor.execute("""
            SELECT
                cs.curriculum_subject_id
            FROM curriculum_subjects cs
            JOIN programs p
                ON cs.program_id = p.program_id
            WHERE p.program_code = ?
              AND cs.year_level = ?
              AND cs.semester = ?
            ORDER BY cs.display_order
        """, (program_code, year_level, semester))

        curriculum_subjects = cursor.fetchall()

        if not curriculum_subjects:
            return False, "No curriculum subjects found."

        added_count = 0

        for subject in curriculum_subjects:
            cursor.execute("""
                SELECT student_subject_id
                FROM student_subjects
                WHERE student_record_id = ?
                  AND curriculum_subject_id = ?
                  AND academic_period_id = ?
            """, (
                student_record_id,
                subject[0],
                academic_period_id
            ))

            if cursor.fetchone() is None:
                cursor.execute("""
                    INSERT INTO student_subjects
                    (
                        student_record_id,
                        curriculum_subject_id,
                        academic_period_id,
                        status
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    student_record_id,
                    subject[0],
                    academic_period_id,
                    "For Assessment"
                ))

                added_count += 1

        connection.commit()

        return True, f"{added_count} subjects assigned successfully."

    except Exception as error:
        connection.rollback()
        print("Error assigning semester subjects:", error)
        return False, str(error)

    finally:
        connection.close()


def _is_passing_grade(value):
    """
    Returns True only if the grade is a valid numeric value
    between 1.00 and 3.00, inclusive.
    """
    try:
        grade = Decimal(str(value).strip())

        if not grade.is_finite():
            return False

        return Decimal("1.00") <= grade <= Decimal("3.00")

    except (InvalidOperation, ValueError, TypeError):
        return False



def _normalize_prerequisite(value):
    """Normalize subject codes and titles for matching."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _get_year_number(year_level):
    """Convert year-level labels into numbers."""
    value = year_level.strip().lower()

    year_numbers = {
        "first year": 1,
        "second year": 2,
        "third year": 3,
        "fourth year": 4,
        "1st year": 1,
        "2nd year": 2,
        "3rd year": 3,
        "4th year": 4
    }

    return year_numbers.get(value)


def check_subject_prerequisites(student_record_id, curriculum_subject_id):
    """
    Check all prerequisites of a selected curriculum subject.

    A subject prerequisite is satisfied only if the student
    has a released passing grade (1.00 to 3.00).

    Year-standing requirements are checked against the
    student's current year level.

    Returns a list of prerequisite status dictionaries.
    """

    connection = connect_db()
    cursor = connection.cursor()

    try:
        # Get student program, year level, and target prerequisite
        cursor.execute("""
            SELECT
                st.program,
                st.year_level,
                cs.prerequisite
            FROM students st
            JOIN curriculum_subjects cs
                ON cs.curriculum_subject_id = ?
            JOIN programs p
                ON p.program_id = cs.program_id
            WHERE st.student_record_id = ?
              AND UPPER(TRIM(st.program)) =
                  UPPER(TRIM(p.program_code))
        """, (curriculum_subject_id, student_record_id))

        student_data = cursor.fetchone()

        if student_data is None:
            return [{
                "prerequisite": "Student or subject not found",
                "satisfied": False,
                "message": "Unable to validate prerequisites."
            }]

        program_code, year_level, prerequisite_text = student_data

        if not prerequisite_text or not prerequisite_text.strip():
            return []

        # Get all subjects in the student's program
        cursor.execute("""
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title
            FROM curriculum_subjects cs
            JOIN subjects s
                ON s.subject_id = cs.subject_id
            JOIN programs p
                ON p.program_id = cs.program_id
            WHERE UPPER(TRIM(p.program_code)) =
                  UPPER(TRIM(?))
        """, (program_code,))

        curriculum_subjects = cursor.fetchall()

        # Separate multiple prerequisites
        prerequisites = [
            item.strip()
            for item in re.split(r"[,;]", prerequisite_text)
            if item.strip()
        ]

        results = []

        for prerequisite in prerequisites:

            # Check year-standing requirements
            standing_match = re.fullmatch(
                r"(\d+)(?:st|nd|rd|th)\s+year\s+standing",
                prerequisite,
                re.IGNORECASE
            )

            if standing_match:
                required_year = int(standing_match.group(1))
                student_year = _get_year_number(year_level)

                satisfied = (
                    student_year is not None
                    and student_year >= required_year
                )

                results.append({
                    "prerequisite": prerequisite,
                    "satisfied": satisfied,
                    "message": (
                        "Year standing requirement satisfied."
                        if satisfied
                        else "Year standing requirement not yet satisfied."
                    )
                })

                continue


            # Match prerequisite by subject code or title
            normalized_prerequisite = _normalize_prerequisite(
                prerequisite
            )

            code_matches = []
            title_matches = []

            for subject in curriculum_subjects:
                curriculum_id, subject_code, subject_title = subject

                if (
                    normalized_prerequisite
                    == _normalize_prerequisite(subject_code)
                ):
                    code_matches.append(curriculum_id)

                elif (
                    normalized_prerequisite
                    == _normalize_prerequisite(subject_title)
                ):
                    title_matches.append(curriculum_id)

            # Prioritize exact subject code matches.
            if code_matches:
                matching_ids = code_matches

            elif title_matches:
                if len(title_matches) > 1:
                    results.append({
                        "prerequisite": prerequisite,
                        "satisfied": False,
                        "message": (
                            "Ambiguous prerequisite title. "
                            "Please verify curriculum data."
                        )
                    })

                    continue

                matching_ids = title_matches

            else:
                results.append({
                    "prerequisite": prerequisite,
                    "satisfied": False,
                    "message": (
                        "Unresolved prerequisite. "
                        "Please verify curriculum data."
                    )
                })

                continue

            # Check for a released passing grade
            passed = False


            for matched_id in matching_ids:
                cursor.execute("""
                    SELECT g.final_grade
                    FROM student_subjects ss
                    JOIN grades g
                        ON g.student_subject_id =
                           ss.student_subject_id
                    WHERE ss.student_record_id = ?
                      AND ss.curriculum_subject_id = ?
                      AND g.is_released = 1
                """, (student_record_id, matched_id))

                grade_rows = cursor.fetchall()

                if any(
                    _is_passing_grade(row[0])
                    for row in grade_rows
                ):
                    passed = True
                    break

            results.append({
                "prerequisite": prerequisite,
                "satisfied": passed,
                "message": (
                    "Prerequisite completed."
                    if passed
                    else "No released passing grade found."
                )
            })

        return results

    except Exception as error:
        print("Error checking prerequisites:", error)

        return [{
            "prerequisite": "Validation error",
            "satisfied": False,
            "message": str(error)
        }]

    finally:
        connection.close()

# Official grade values accepted by the Registrar grade-entry workflow.
APPROVED_GRADES = (
    "1.00", "1.25", "1.50", "1.75", "2.00", "2.25",
    "2.50", "2.75", "3.00", "4.00", "5.00", "INC"
)


def _validate_registrar(registrar_user_id, cursor):
    """Allow grade changes only from an account with the Registrar role."""
    cursor.execute(
        "SELECT role FROM users WHERE user_id = ?",
        (registrar_user_id,)
    )
    user = cursor.fetchone()

    return user is not None and user[0] in ("Registrar", "Admin")


def save_student_subject_grade(
    student_subject_id,
    final_grade,
    registrar_user_id
):
    """
    Save an approved grade as unreleased.
    A released grade cannot be edited through this function.
    """
    grade_value = str(final_grade).strip().upper()

    if grade_value not in APPROVED_GRADES:
        return False, "Invalid grade. Please select an approved grade value."

    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar accounts can encode grades."

        cursor.execute("""
            SELECT grade_id, is_released
            FROM grades
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        existing_grade = cursor.fetchone()

        if existing_grade and existing_grade[1]:
            return False, "This grade has already been released and cannot be edited."

        if existing_grade:
            cursor.execute("""
                UPDATE grades
                SET final_grade = ?,
                    encoded_by = ?,
                    encoded_at = CURRENT_TIMESTAMP
                WHERE student_subject_id = ?
                  AND is_released = 0
            """, (grade_value, registrar_user_id, student_subject_id))
        else:
            cursor.execute("""
                INSERT INTO grades
                (student_subject_id, final_grade, is_released, encoded_by)
                VALUES (?, ?, 0, ?)
            """, (student_subject_id, grade_value, registrar_user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The grade was not saved. Please refresh and try again."

        connection.commit()
        return True, "Grade saved successfully as unreleased."

    except Exception as error:
        connection.rollback()
        print("Error saving student subject grade:", error)
        return False, str(error)

    finally:
        connection.close()


def release_student_subject_grade(student_subject_id, registrar_user_id):
    """
    Release an already encoded approved grade so it can appear
    in the student's curriculum checklist.
    """
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar accounts can release grades."

        cursor.execute("""
            SELECT final_grade, is_released
            FROM grades
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        grade_record = cursor.fetchone()

        if grade_record is None or not grade_record[0]:
            return False, "No saved grade was found for this subject."

        grade_value = str(grade_record[0]).strip().upper()
        if grade_value not in APPROVED_GRADES:
            return False, "The saved grade is invalid. Please correct it before release."

        if grade_record[1]:
            return False, "This grade has already been released."

        cursor.execute("""
            UPDATE grades
            SET is_released = 1
            WHERE student_subject_id = ?
              AND is_released = 0
        """, (student_subject_id,))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The grade could not be released. Please refresh and try again."

        connection.commit()
        return True, "Grade released successfully."

    except Exception as error:
        connection.rollback()
        print("Error releasing student subject grade:", error)
        return False, str(error)

    finally:
        connection.close()



def is_registrar_account(registrar_user_id):
    """Check whether the supplied user ID belongs to a Registrar."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM users WHERE user_id = ? AND role IN (?, ?)",
            (registrar_user_id, "Registrar", "Admin")
        )
        return cursor.fetchone() is not None
    except Exception as error:
        print("Error validating Registrar account:", error)
        return False
    finally:
        connection.close()


def get_registrar_students(search_term=""):
    """Return student accounts for the Registrar's grade-management list."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        query = """
            SELECT
                st.student_record_id,
                st.student_id,
                u.full_name,
                st.program,
                st.year_level
            FROM students st
            JOIN users u ON u.user_id = st.user_id
            WHERE u.role = 'Student'
        """
        parameters = []
        term = str(search_term or "").strip()
        if term:
            pattern = "%" + term + "%"
            query += """
                AND (
                    st.student_id LIKE ?
                    OR u.full_name LIKE ?
                    OR st.program LIKE ?
                )
            """
            parameters.extend([pattern, pattern, pattern])
        query += " ORDER BY u.full_name COLLATE NOCASE"
        cursor.execute(query, parameters)
        return cursor.fetchall()
    except Exception as error:
        print("Error retrieving Registrar student list:", error)
        return []
    finally:
        connection.close()


def get_registrar_academic_periods():
    """Return academic periods, newest first."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY academic_period_id DESC
        """)
        return cursor.fetchall()
    except Exception as error:
        print("Error retrieving academic periods:", error)
        return []
    finally:
        connection.close()
