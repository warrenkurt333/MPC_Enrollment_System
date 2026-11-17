
import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(
    BASE_DIR,
    "database",
    "Enrollment_test.db"
)

connection = sqlite3.connect(DATABASE_PATH)
cursor = connection.cursor()
cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    ORDER BY name
""")

print("ALL TABLES:")
for table in cursor.fetchall():
    print(table[0])