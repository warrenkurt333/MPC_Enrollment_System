
from DB_login import connect_db

connection = connect_db()
cursor = connection.cursor()

student_record_id = 4
curriculum_ids = [23, 29]

for curriculum_id in curriculum_ids:
    cursor.execute("""
        SELECT
            s.subject_code,
            s.subject_title,
            ss.academic_period_id,
            g.final_grade,
            g.is_released
        FROM student_subjects ss
        JOIN curriculum_subjects cs
            ON cs.curriculum_subject_id = ss.curriculum_subject_id
        JOIN subjects s
            ON s.subject_id = cs.subject_id
        LEFT JOIN grades g
            ON g.student_subject_id = ss.student_subject_id
        WHERE ss.student_record_id = ?
          AND ss.curriculum_subject_id = ?
    """, (student_record_id, curriculum_id))

    print(cursor.fetchall())

connection.close()
