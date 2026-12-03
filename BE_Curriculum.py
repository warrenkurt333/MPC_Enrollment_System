from DB_login import connect_db



def _is_active_student(cursor, user_id):
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (user_id,))
    account = cursor.fetchone()
    return bool(account and account[0] == "Student" and account[1] == "Active")

def normalize_curriculum_year_level(value):
    """Normalize legacy and current year-level labels for curriculum matching."""
    raw = str(value or "").strip().casefold()
    aliases = {
        "1st year": "1st Year",
        "first year": "1st Year",
        "2nd year": "2nd Year",
        "second year": "2nd Year",
        "3rd year": "3rd Year",
        "third year": "3rd Year",
        "4th year": "4th Year",
        "fourth year": "4th Year",
        "irregular": "Irregular",
        "transferee": "Transferee",
    }
    return aliases.get(raw, str(value or "").strip())


def get_programs():
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT program_id, program_code, program_name
        FROM programs
        ORDER BY program_code
    """)

    programs = cursor.fetchall()

    connection.close()

    return programs


def get_program_id(program_code):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT program_id
        FROM programs
        WHERE UPPER(program_code) = UPPER(?)
    """, (program_code.strip(),))

    result = cursor.fetchone()

    connection.close()

    if result is None:
        return None

    return result[0]





def add_curriculum_subject(
    admin_user_id,
    program_code,
    subject_code,
    subject_title,
    units,
    year_level,
    semester,
    prerequisite=None,
    corequisite=None,
    display_order=1
):
    """Compatibility wrapper for Admin-authorized curriculum creation."""
    from BE_AdminCurriculum import add_admin_curriculum_subject

    return add_admin_curriculum_subject(
        admin_user_id,
        program_code,
        subject_code,
        subject_title,
        units,
        year_level,
        semester,
        prerequisite,
        corequisite,
        display_order
    )


def get_curriculum_subjects(program_code, year_level=None, semester=None):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        query = """
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                cs.prerequisite,
                cs.corequisite,
                cs.display_order
            FROM curriculum_subjects cs
            JOIN subjects s
                ON cs.subject_id = s.subject_id
            JOIN programs p
                ON cs.program_id = p.program_id
            WHERE UPPER(p.program_code) = UPPER(?)
        """

        parameters = [program_code.strip()]

        if year_level is not None:
            normalized_year = normalize_curriculum_year_level(year_level).casefold()
            year_aliases = {
                "1st year": ("1st year", "first year"),
                "2nd year": ("2nd year", "second year"),
                "3rd year": ("3rd year", "third year"),
                "4th year": ("4th year", "fourth year"),
            }
            matching_year_labels = year_aliases.get(normalized_year, (normalized_year,))
            placeholders = ", ".join("?" for _ in matching_year_labels)
            query += f" AND LOWER(TRIM(cs.year_level)) IN ({placeholders})"
            parameters.extend(matching_year_labels)

        if semester is not None:
            query += " AND LOWER(TRIM(cs.semester)) = LOWER(TRIM(?))"
            parameters.append(semester)

        query += """
            ORDER BY
                CASE LOWER(TRIM(cs.year_level))
                    WHEN '1st year' THEN 1
                    WHEN 'first year' THEN 1
                    WHEN '2nd year' THEN 2
                    WHEN 'second year' THEN 2
                    WHEN '3rd year' THEN 3
                    WHEN 'third year' THEN 3
                    WHEN '4th year' THEN 4
                    WHEN 'fourth year' THEN 4
                    ELSE 5
                END,
                CASE cs.semester
                    WHEN 'First Semester' THEN 1
                    WHEN 'Second Semester' THEN 2
                    WHEN 'Mid-Year Term' THEN 3
                    WHEN 'Summer' THEN 4
                    ELSE 5
                END,
                cs.display_order,
                s.subject_code
        """

        cursor.execute(query, parameters)
        subjects = cursor.fetchall()

        return subjects

    except Exception as error:
        print("Error retrieving curriculum:", error)
        return []

    finally:
        connection.close()



def get_full_curriculum(program_code):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                cs.prerequisite,
                cs.corequisite,
                cs.display_order
            FROM curriculum_subjects cs
            JOIN subjects s
                ON cs.subject_id = s.subject_id
            JOIN programs p
                ON cs.program_id = p.program_id
            WHERE UPPER(TRIM(p.program_code)) = UPPER(TRIM(?))
            ORDER BY
                CASE LOWER(TRIM(cs.year_level))
                    WHEN '1st year' THEN 1
                    WHEN 'first year' THEN 1
                    WHEN '2nd year' THEN 2
                    WHEN 'second year' THEN 2
                    WHEN '3rd year' THEN 3
                    WHEN 'third year' THEN 3
                    WHEN '4th year' THEN 4
                    WHEN 'fourth year' THEN 4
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
        """, (program_code,))

        return cursor.fetchall()

    except Exception as error:
        print("Error retrieving full curriculum:", error)
        return []

    finally:
        connection.close()






























if __name__ == "__main__":

    for program_code in ["BSCpE", "BSECE"]:

        print("\n================================")
        print("PROGRAM:", program_code)
        print("================================")

        subjects = get_full_curriculum(program_code)

        print("Total Subjects:", len(subjects))

        total_units = sum(subject[3] for subject in subjects)

        print("Total Units:", total_units)

        for subject in subjects:
            print(
                subject[4],
                "-",
                subject[5],
                "-",
                subject[1],
                "-",
                subject[2],
                "-",
                subject[3],
                "units"
            )


def get_student_curriculum_grades(user_id, program_code, *, allow_inactive=False):
    """
    Return the student's curriculum with released grades, if available.
    Grades are matched through the student's own student_subject records.
    Unreleased or missing grades are returned as None.
    """
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not allow_inactive and not _is_active_student(cursor, user_id):
            return []

        cursor.execute("""
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                cs.prerequisite,
                cs.corequisite,
                COALESCE(
                    (
                        SELECT NULLIF(TRIM(ss.instructor_name), '')
                        FROM student_subjects ss
                        WHERE ss.student_record_id = st.student_record_id
                          AND ss.curriculum_subject_id = cs.curriculum_subject_id
                          AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                        ORDER BY ss.created_at ASC, ss.student_subject_id DESC
                        LIMIT 1
                    ),
                    (
                        SELECT NULLIF(TRIM(ers.student_reported_instructor), '')
                        FROM enrollment_requests er
                        JOIN enrollment_request_subjects ers
                            ON ers.request_id = er.request_id
                        WHERE er.student_record_id = st.student_record_id
                          AND UPPER(TRIM(ers.subject_code)) = UPPER(TRIM(s.subject_code))
                          AND NULLIF(TRIM(COALESCE(ers.student_reported_instructor, '')), '') IS NOT NULL
                        ORDER BY er.request_id DESC, ers.request_subject_id DESC
                        LIMIT 1
                    )
                ) AS instructor_name,
                COALESCE(
                    (
                        SELECT g.final_grade
                        FROM student_subjects ss
                        JOIN grades g
                            ON g.student_subject_id = ss.student_subject_id
                        WHERE ss.student_record_id = st.student_record_id
                          AND ss.curriculum_subject_id = cs.curriculum_subject_id
                          AND g.is_released = 1
                          AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                        ORDER BY
                            ss.created_at ASC,
                            ss.student_subject_id DESC
                        LIMIT 1
                    ),
                    (
                        SELECT ers.previous_grade
                        FROM enrollment_requests er
                        JOIN enrollment_request_subjects ers
                            ON ers.request_id = er.request_id
                        WHERE er.student_record_id = st.student_record_id
                          AND er.status = 'Grades Released'
                          AND COALESCE(ers.previous_grade_released, 0) = 1
                          AND NOT EXISTS (
                              SELECT 1
                              FROM student_subjects ss_drop
                              WHERE ss_drop.student_record_id = st.student_record_id
                                AND ss_drop.curriculum_subject_id = cs.curriculum_subject_id
                                AND UPPER(TRIM(COALESCE(ss_drop.status, ''))) = 'DROP'
                          )
                          AND UPPER(TRIM(ers.subject_code)) = UPPER(TRIM(s.subject_code))
                          AND ers.previous_grade IS NOT NULL
                        ORDER BY er.request_id DESC, ers.request_subject_id DESC
                        LIMIT 1
                    )
                ) AS released_grade
            FROM students st
            JOIN programs p
                ON UPPER(TRIM(p.program_code)) = UPPER(TRIM(?))
            JOIN curriculum_subjects cs
                ON cs.program_id = p.program_id
            JOIN subjects s
                ON s.subject_id = cs.subject_id
            WHERE st.user_id = ?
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
        """, (program_code, user_id))

        return cursor.fetchall()

    except Exception as error:
        print("Error retrieving student curriculum grades:", error)
        return []

    finally:
        connection.close()

def get_student_enrolled_date(user_id, *, allow_inactive=False):
    """Return the date the student's latest released EAF made the enrollment Enrolled."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not allow_inactive and not _is_active_student(cursor, user_id):
            return "Not yet enrolled"

        cursor.execute("""
            SELECT ea.released_at
            FROM students st
            JOIN enrollments e
                ON e.student_record_id = st.student_record_id
            JOIN enrollment_assessments ea
                ON ea.enrollment_id = e.enrollment_id
            WHERE st.user_id = ?
              AND e.status = 'Enrolled'
              AND ea.status = 'Released'
              AND ea.released_at IS NOT NULL
            ORDER BY ea.released_at DESC, ea.assessment_id DESC
            LIMIT 1
        """, (user_id,))
        row = cursor.fetchone()
        if not row or not row[0]:
            return "Not yet enrolled"
        return str(row[0]).split(" ")[0]
    except Exception as error:
        print("Error retrieving student enrollment date:", error)
        return "Unavailable"
    finally:
        connection.close()
