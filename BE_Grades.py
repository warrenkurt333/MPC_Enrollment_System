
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
                        academic_period_id
                    )
                    VALUES (?, ?, ?)
                """, (
                    student_record_id,
                    subject[0],
                    academic_period_id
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