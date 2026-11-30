# Database Architecture Migrations

All new schema changes are versioned in `db_migrations.py` and applied by
`DB_login.create_tables()`. Each migration is recorded once in
`schema_migrations`; migrations are additive and preserve existing records.

## Program relationships

- `students.program_id` is the normalized foreign-key relationship to
  `programs.program_id`.
- The legacy `students.program` code remains temporarily for compatibility
  with existing screens and queries.
- Existing student rows are backfilled by matching the normalized program code.
- Insert/update triggers keep the legacy code and normalized ID consistent.
- Review any student row whose `program_id` remains NULL before treating the
  migration as complete; the original text is preserved for manual correction.

## Prerequisite and corequisite relationships

- `curriculum_subject_relationships` stores typed links between curriculum
  subjects, with foreign keys, duplicate prevention, and a same-program rule.
- `relationship_type` is restricted to `Prerequisite` or `Corequisite`.
- Legacy text fields are retained for compatibility. Automatic backfill occurs
  only when a legacy value exactly matches a subject code in the same program.
  Free-form, ambiguous, or unmatched values are preserved and must be reviewed;
  the migration does not guess at their meaning.
- The normalized table is the target source for future prerequisite/corequisite
  validation changes; legacy application readers must be migrated before the
  old text columns can be removed.

## Status constraints

- `workflow_status_catalog` records allowed status values per table.
- For tables that already contain status values at migration time, those values
  are registered and database triggers reject unregistered values.
- Empty status tables are intentionally not given a restrictive trigger until
  their initial vocabulary is defined, preventing the migration from blocking
  first-time workflow inserts. Add the intended values to the catalog before
  enabling constraints for those tables.
- Status transitions remain governed by the workflow transition rules; the
  catalog validates vocabulary, not whether a particular transition is allowed.

## Deployment

1. Back up the SQLite database.
2. Run the application startup/schema initialization.
3. Run `python -m unittest Test_DatabaseArchitectureMigrations -v`.
4. Review NULL `students.program_id` values and unresolved legacy prerequisite
   or corequisite text before removing any compatibility fields.
