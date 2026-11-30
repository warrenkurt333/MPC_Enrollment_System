# Student Data Management Improvements

## Financial values

The core `DB_login.py` schema currently has no dedicated fee, payment, or
assessment-amount columns to migrate. Do not invent a schema or reinterpret
unknown legacy values. New financial tables/columns should store monetary
amounts as INTEGER minor units (for PHP, centavos), not SQLite REAL/FLOAT.
`financial_types.py` provides Decimal-based conversion and formatting helpers.
Callers must pass strings, integers, or Decimal values; floats are rejected to
avoid binary floating-point rounding.

## Grade storage

- Existing `grades.final_grade` is retained as the compatibility/display value.
- `final_grade_numeric` stores numeric marks as REAL.
- `final_grade_symbol` stores non-numeric marks as normalized uppercase codes.
- Insert/update triggers keep the typed projections synchronized with the legacy
  value. Existing values are backfilled by the versioned migration.
- No grading range or pass/fail rule is assumed; those rules must match the
  institution's approved grading policy.

## LRN uniqueness

- LRN remains optional, but a supplied value must contain exactly 12 digits.
- New or changed LRNs must be unique across student profiles.
- A partial unique index is installed when existing nonblank LRNs are already
  unique. If legacy duplicates exist, they are preserved for manual review and
  the database triggers still prevent additional duplicate assignments.
- Before resolving legacy duplicates, verify the correct LRN against official
  student records. The migration never guesses or changes an existing LRN.

## Student profile field ownership

- `users.full_name` is the authoritative account/student name.
  `student_profile_details.student_name` remains for compatibility and is
  synchronized in both directions.
- `users.email` is the account/login email. The profile's
  `email_address` is retained as a separate contact field; they are not
  silently overwritten because they may represent different addresses.
- `students.year_level` is the authoritative enrollment year/classification.
  Profile `year_major` is retained as a separate legacy form field until its
  exact meaning and UI usage are confirmed.
- `student_profile_details.student_status` is a legacy column not included in
  the profile API's current `PROFILE_FIELDS`; it is preserved, not guessed or
  merged into enrollment status.

## Migration and verification

The changes are applied once by `db_migrations.py` under migration ID
`2026_12_student_data_management`.

Run:
```bash
python -m unittest Test_StudentDataManagement -v
```

Back up the database before deployment. Review existing duplicate LRNs and
confirm the school's official grade scale and finance schema before retiring
any legacy fields or applying domain-specific constraints.
