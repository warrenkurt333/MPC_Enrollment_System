from DB_login import connect_db

connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT
        s.subject_code,
        s.subject_title,
        cs.prerequisite
    FROM curriculum_subjects cs
    JOIN subjects s
        ON cs.subject_id = s.subject_id
    WHERE cs.prerequisite IS NOT NULL
      AND TRIM(cs.prerequisite) != ''
    ORDER BY s.subject_code
""")

subjects = cursor.fetchall()

for subject in subjects:
    print(subject)

connection.close()