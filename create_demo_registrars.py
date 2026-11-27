"""Create 12 demo Registrar accounts and assignments in Enrollment.db.

This script does not run migrations or create tables. It requires the existing
registrar_assignments table and both program records to be present.
"""
import os
import shutil
import sqlite3
from datetime import datetime

from DB_login import DATABASE_PATH
from BE_Login import hash_password, validate_password_strength

PASSWORD = "DemoRegistrar2026!"
PROGRAMS = {
    "BSCpE": "cpe",
    "BSECE": "ece",
}
SLOTS = (
    ("1st Year", "y1"),
    ("2nd Year", "y2"),
    ("3rd Year", "y3"),
    ("4th Year", "y4"),
    ("Irregular", "irregular"),
    ("Transferee", "transferee"),
)


def main():
    db_path = os.path.abspath(DATABASE_PATH)
    if os.path.basename(db_path).lower() != "enrollment.db":
        raise SystemExit(
            "STOP: This script only targets Enrollment.db. "
            f"Active database: {db_path}"
        )
    if not os.path.isfile(db_path):
        raise SystemExit(f"STOP: Database not found: {db_path}")

    valid, reason = validate_password_strength(PASSWORD)
    if not valid:
        raise SystemExit(f"STOP: Temporary password rejected: {reason}")

    plans = []
    for program, prefix in PROGRAMS.items():
        for slot, suffix in SLOTS:
            plans.append((
                program, slot,
                f"registrar.{prefix}.{suffix}@mpes.test",
                f"DEMO Registrar {prefix.upper()} {slot}",
            ))

    print(f"TARGET DATABASE: {db_path}")
    print(f"PLANNED DEMO REGISTRAR ACCOUNTS: {len(plans)}")
    print("Existing accounts and staff assignments will not be overwritten.")
    if input("Type CREATE-DEMO-REGISTRARS to continue: ").strip() != "CREATE-DEMO-REGISTRARS":
        print("Cancelled. No changes made.")
        return

    backup = db_path + ".backup_before_registrar_demo_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(db_path, backup)
    print(f"BACKUP CREATED: {backup}")

    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    try:
        user_columns = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        required_user_columns = {
            "user_id", "full_name", "email", "password", "role",
            "must_change_password"
        }
        if not required_user_columns.issubset(user_columns):
            raise RuntimeError("users schema is missing required columns.")
        assignment_columns = {r[1] for r in con.execute("PRAGMA table_info(registrar_assignments)")}
        if not {"user_id", "program_id", "slot"}.issubset(assignment_columns):
            raise RuntimeError("registrar_assignments table is missing or incomplete.")

        program_ids = {}
        for code in PROGRAMS:
            row = con.execute(
                "SELECT program_id FROM programs WHERE program_code = ?", (code,)
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Program {code} not found.")
            program_ids[code] = row[0]

        staff_before = con.execute("""
            SELECT user_id, full_name, email, password, role,
                   must_change_password, security_question, security_answer_hash
            FROM users WHERE role <> 'Student' ORDER BY user_id
        """).fetchall()

        prepared = []
        already_complete = 0
        preserved_assignments = []
        active_plans = []
        for program, slot, email, full_name in plans:
            user = con.execute(
                "SELECT user_id, role FROM users WHERE email = ?", (email,)
            ).fetchone()
            if user and user[1] != "Registrar":
                raise RuntimeError(f"Email {email} is already used by role {user[1]}.")
            user_id = user[0] if user else None

            occupied = con.execute(
                "SELECT user_id FROM registrar_assignments WHERE program_id = ? AND slot = ?",
                (program_ids[program], slot),
            ).fetchone()
            if occupied and occupied[0] != user_id:
                assigned = con.execute(
                    "SELECT full_name, email, role FROM users WHERE user_id = ?",
                    (occupied[0],),
                ).fetchone()
                if not assigned or assigned[2] != "Registrar":
                    raise RuntimeError(
                        f"{program} / {slot} is occupied by a non-Registrar account."
                    )
                preserved_assignments.append((program, slot, assigned[0], assigned[1]))
                continue

            active_plans.append((program, slot, email, full_name))
            existing = None
            if user_id is not None:
                existing = con.execute(
                    "SELECT program_id, slot FROM registrar_assignments WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                if existing and existing != (program_ids[program], slot):
                    raise RuntimeError(f"{email} already has a different assignment.")
                if existing:
                    already_complete += 1
            prepared.append((program, slot, email, full_name, user_id, bool(existing)))

        users_added = assignments_added = 0
        try:
            with con:
                for program, slot, email, full_name, user_id, has_assignment in prepared:
                    if user_id is None:
                        cur = con.execute("""
                            INSERT INTO users
                                (full_name, email, password, role, must_change_password)
                            VALUES (?, ?, ?, 'Registrar', 1)
                        """, (full_name, email, hash_password(PASSWORD)))
                        user_id = cur.lastrowid
                        users_added += 1
                    if not has_assignment:
                        con.execute("""
                            INSERT INTO registrar_assignments (user_id, program_id, slot)
                            VALUES (?, ?, ?)
                        """, (user_id, program_ids[program], slot))
                        assignments_added += 1
        except Exception:
            con.rollback()
            raise

        staff_after = [
            con.execute("""
                SELECT user_id, full_name, email, password, role,
                       must_change_password, security_question, security_answer_hash
                FROM users WHERE user_id = ?
            """, (row[0],)).fetchone()
            for row in staff_before
        ]
        demo_users = con.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'Registrar' AND email LIKE 'registrar.%@mpes.test'"
        ).fetchone()[0]
        demo_assignments = con.execute("""
            SELECT COUNT(*) FROM registrar_assignments ra
            JOIN users u ON u.user_id = ra.user_id
            WHERE u.role = 'Registrar' AND u.email LIKE 'registrar.%@mpes.test'
        """).fetchone()[0]

        if staff_after != staff_before:
            raise RuntimeError("Existing staff/Admin verification failed.")
        expected_demo_count = len(active_plans)
        if demo_users != expected_demo_count or demo_assignments != expected_demo_count:
            raise RuntimeError(
                f"Expected {expected_demo_count} demo Registrar accounts and assignments."
            )
        total_target_assignments = 0
        for program, slot, _, _ in plans:
            total_target_assignments += con.execute(
                "SELECT COUNT(*) FROM registrar_assignments WHERE program_id = ? AND slot = ?",
                (program_ids[program], slot),
            ).fetchone()[0]
        if total_target_assignments != len(plans):
            raise RuntimeError("Not all target Registrar slots are assigned exactly once.")

        print("\nREGISTRAR DEMO SETUP SUCCESSFUL")
        print(f"New accounts created: {users_added}")
        print(f"New assignments created: {assignments_added}")
        print(f"Already-complete accounts: {already_complete}")
        print(f"New demo Registrar accounts verified: {demo_users}")
        print(f"New demo Registrar assignments verified: {demo_assignments}")
        print(f"Existing Registrar assignments preserved: {len(preserved_assignments)}")
        for program, slot, name, email in preserved_assignments:
            print(f"  PRESERVED: {program} / {slot} -> {name} ({email})")
        print(f"All target Registrar slots assigned: {total_target_assignments}/{len(plans)}")
        print(f"Existing Admin/staff records preserved: {len(staff_after)} verified")
        print(f"Backup retained at: {backup}")
        print(f"Temporary password: {PASSWORD}")
        print("Demo Registrar emails:")
        for _, _, email, _ in active_plans:
            print(f"  {email}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
