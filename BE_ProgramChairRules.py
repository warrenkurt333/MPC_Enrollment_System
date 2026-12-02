"""Shared Program Chair subject-rule helpers used by individual enrollment workflows.

Bulk assignment has been removed; these helpers remain because individual
subject assignment and enrollment editing still validate corequisites and
record assignment audit history.
"""
import re

from BE_Grades import _is_passing_grade


def _normalize_subject_reference(value):
    return "".join(character for character in str(value or "").upper() if character.isalnum())


def _corequisite_warnings(cursor, student_record_id, subject, curriculum, selected_ids):
    """Return missing corequisite warnings; simultaneous selections satisfy one another."""
    text = str(subject.get("corequisite") or "").strip()
    if not text:
        return []

    references = [part.strip() for part in re.split(r"[,;]", text) if part.strip()]
    warnings = []
    for reference in references:
        normalized = _normalize_subject_reference(reference)
        matches = [
            row for row in curriculum
            if normalized in {
                _normalize_subject_reference(row.get("subject_code")),
                _normalize_subject_reference(row.get("subject_title"))
            }
        ]
        if len(matches) != 1:
            warnings.append(
                f"{subject['subject_code']}: corequisite '{reference}' "
                "could not be uniquely matched in the curriculum"
            )
            continue

        coreq = matches[0]
        coreq_id = coreq["curriculum_subject_id"]
        if coreq_id in selected_ids:
            continue

        cursor.execute("""
            SELECT g.final_grade
            FROM student_subjects ss
            JOIN grades g ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ?
              AND ss.curriculum_subject_id = ?
              AND g.is_released = 1
              AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
        """, (student_record_id, coreq_id))
        grades = [row[0] for row in cursor.fetchall()]
        if not any(_is_passing_grade(grade) for grade in grades):
            warnings.append(
                f"{subject['subject_code']}: corequisite not completed "
                f"or selected concurrently ({coreq.get('subject_code', reference)})"
            )
    return warnings


def _subject_rule_violations(
    cursor, student_record_id, subjects, curriculum, selected_ids
):
    """Return prerequisite/corequisite violations that must block assignment."""
    violations = []
    for subject in subjects:
        for prerequisite in subject.get("prerequisite_status") or []:
            if prerequisite.get("satisfied") is not True:
                violations.append(
                    f"{subject.get('subject_code', 'Subject')}: prerequisite "
                    f"'{prerequisite.get('prerequisite', 'unspecified')}' "
                    "is not satisfied"
                )
        violations.extend(_corequisite_warnings(
            cursor, student_record_id, subject, curriculum, selected_ids
        ))
    return sorted(set(violations))


def _previously_passed_subject_violations(
    cursor, student_record_id, subjects
):
    """Block re-enrollment in subjects with a prior released passing grade.

    Failed, incomplete, unreleased, and dropped attempts remain eligible for
    review as retakes; only a released passing grade completes the subject.
    """
    violations = []
    for subject in subjects:
        curriculum_subject_id = subject.get("curriculum_subject_id")
        cursor.execute("""
            SELECT g.final_grade
            FROM student_subjects ss
            JOIN grades g ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ?
              AND ss.curriculum_subject_id = ?
              AND g.is_released = 1
              AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
        """, (student_record_id, curriculum_subject_id))
        if any(_is_passing_grade(row[0]) for row in cursor.fetchall()):
            violations.append(
                f"{subject.get('subject_code', 'Subject')} was already completed "
                "with a released passing grade and cannot be assigned again."
            )
    return sorted(set(violations))


def _ensure_assignment_audit_table(cursor):
    """Create the audit table used by individual Program Chair enrollment edits."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS program_chair_assignment_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            changed_by INTEGER NOT NULL,
            action TEXT NOT NULL,
            subject_ids TEXT NOT NULL,
            warnings TEXT,
            override_reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
