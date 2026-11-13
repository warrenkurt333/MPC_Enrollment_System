
from DB_login import connect_db

connection = connect_db()
cursor = connection.cursor()

programs = ["BSCpE", "BSECE"]

for program_code in programs:

    print("\n====================================")
    print("PROGRAM:", program_code)
    print("====================================")

    cursor.execute("""
        SELECT
            cs.year_level,
            cs.semester,
            COUNT(cs.curriculum_subject_id),
            SUM(s.units)
        FROM curriculum_subjects cs
        JOIN subjects s
            ON cs.subject_id = s.subject_id
        JOIN programs p
            ON cs.program_id = p.program_id
        WHERE UPPER(p.program_code) = UPPER(?)
        GROUP BY cs.year_level, cs.semester
        ORDER BY
            CASE cs.year_level
                WHEN 'First Year' THEN 1
                WHEN 'Second Year' THEN 2
                WHEN 'Third Year' THEN 3
                WHEN 'Fourth Year' THEN 4
            END,
            CASE cs.semester
                WHEN 'First Semester' THEN 1
                WHEN 'Second Semester' THEN 2
                WHEN 'Mid-Year Term' THEN 3
                WHEN 'Summer' THEN 3
            END
    """, (program_code,))

    results = cursor.fetchall()

    total_subjects = 0
    total_units = 0

    for year, semester, count, units in results:
        print(f"\n{year} - {semester}")
        print("Subjects:", count)
        print("Units:", units)

        total_subjects += count
        total_units += units

    print("\nPROGRAM TOTAL")
    print("Total Subjects:", total_subjects)
    print("Total Units:", total_units)

# Check duplicate curriculum mappings
print("\n====================================")
print("DUPLICATE CURRICULUM CHECK")
print("====================================")

cursor.execute("""
    SELECT
        program_id,
        subject_id,
        year_level,
        semester,
        COUNT(*)
    FROM curriculum_subjects
    GROUP BY
        program_id,
        subject_id,
        year_level,
        semester
    HAVING COUNT(*) > 1
""")

duplicates = cursor.fetchall()

if duplicates:
    print("Duplicates found:")
    for duplicate in duplicates:
        print(duplicate)
else:
    print("No duplicate curriculum mappings found!")

connection.close()
