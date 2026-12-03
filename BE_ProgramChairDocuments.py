import sqlite3

from DB_login import connect_db
from BE_RegistrarAssignments import normalize_program_code
from BE_Curriculum import (
    get_student_curriculum_grades,
    get_student_enrolled_date,
)
from BE_EAF import get_eaf_details


def get_program_chair_student_documents(chair_user_id, student_record_id, academic_period_id):
    """Read-only checklist and EAF access for the Chair's assigned program."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT p.program_code
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users u ON u.user_id = pc.user_id
            WHERE pc.user_id = ? AND u.role = 'Program Chair'
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (chair_user_id,))
        chair = cursor.fetchone()
        if not chair:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT st.user_id, st.program, st.student_id, st.year_level,
                   u.full_name,
                   (SELECT e.enrollment_id
                    FROM enrollments e
                    WHERE e.student_record_id = st.student_record_id
                      AND e.academic_period_id = ?
                    ORDER BY e.enrollment_id DESC LIMIT 1) AS enrollment_id
            FROM students st
            JOIN users u ON u.user_id = st.user_id
            WHERE st.student_record_id = ?
        """, (academic_period_id, student_record_id))
        student = cursor.fetchone()
        if not student:
            return False, "Student record not found."
        if student[5] is None:
            return False, "Access denied. The student has no enrollment in the selected academic period."
        if normalize_program_code(student[1]) != normalize_program_code(chair[0]):
            return False, "Access denied. Student is outside your assigned program."

        user_id, program, student_id, year_level, full_name, enrollment_id = student
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to authorize student documents: {error}"
    finally:
        connection.close()

    checklist = get_student_curriculum_grades(user_id, program, allow_inactive=True)
    enrolled_date = get_student_enrolled_date(user_id, allow_inactive=True)
    eaf_data = None
    if enrollment_id is not None:
        eaf_ok, eaf_result = get_eaf_details(chair_user_id, enrollment_id)
        if eaf_ok:
            eaf_data = eaf_result
        elif "not found" not in str(eaf_result).casefold():
            return False, eaf_result

    return True, {
        "student": {
            "student_id": student_id,
            "full_name": full_name,
            "program": program,
            "year_level": year_level,
        },
        "checklist": checklist,
        "enrolled_date": enrolled_date,
        "eaf": eaf_data,
    }
