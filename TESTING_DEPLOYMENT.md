# Testing and Deployment Readiness

## Automated regression tests

Run the complete test suite from the repository root:

```bash
python -m unittest discover -v
```

Run the focused deployment-readiness tests:

```bash
python -m unittest Test_DeploymentReadiness -v
```

The deployment-readiness tests cover repeatable schema initialization/upgrades, preservation of existing student data, rejection of incomplete required-field inserts, and duplicate enrollment attempts made from separate database connections.

The existing `Test_EAFReleaseStatus.py` suite covers EAF release preconditions, successful release, and the coordinated status updates to Released assessment, Grades Released request, and Enrolled enrollment. It is a focused workflow regression test; it does not replace a full UI-driven Student-to-EAF acceptance test.

## Student-to-EAF end-to-end acceptance test

Use a disposable test database and separate test accounts. Do not use live student records.

1. Student signs in and submits a complete enrollment request for the active academic period.
2. Registrar verifies the request and records any required previous grades.
3. Program Chair verifies the student's previous academic history and approves/assigns eligible subjects.
4. Student reviews the assigned subjects and submits the subject approval.
5. Registrar opens the assessment queue and confirms only eligible submissions appear.
6. Registrar creates the EAF, enters fee items, and saves the draft.
7. Registrar releases the EAF.
8. Confirm the assessment is Released, the matching enrollment is Enrolled, and the associated enrollment request is Grades Released.
9. Sign in as the Student and verify the released enrollment/EAF status is visible.
10. Repeat with a second test student to confirm records do not cross between accounts.

Record the test database, application version/commit, tester, date, and pass/fail result for each step.

## Invalid and incomplete submissions

Verify that the application rejects, without partially saving data:

- Missing required student or enrollment fields.
- Unknown student, academic period, subject, or enrollment identifiers.
- Duplicate submission for the same student and academic period.
- Invalid status transitions or attempts to skip Registrar/Program Chair approval.
- Subjects that fail prerequisite/corequisite rules.
- Empty or invalid previous-grade values where grades are required.
- Negative, non-numeric, or otherwise invalid EAF fee amounts.
- Attempts to release an EAF before all required approvals are complete.

After each rejected operation, confirm the database remains unchanged (transaction rollback) and the user receives a clear validation message.

## Simultaneous-user / concurrency test

Use two separate application sessions and two separate SQLite connections. Attempt the same enrollment submission at nearly the same time, then repeat for competing updates to the same request and EAF. Confirm that database uniqueness and conditional updates prevent duplicates or stale status transitions, that one operation receives a safe conflict/validation result, and that no partial records are left behind.

The automated duplicate-enrollment test checks the database-level uniqueness guarantee across independent connections. A true simultaneous UI stress test still needs to be run against the packaged application.

## Database migration and upgrade test

1. Copy a representative older database to a disposable test location.
2. Back it up before launching the new version.
3. Launch the new version and allow schema initialization/migrations to run.
4. Confirm existing users, students, enrollments, grades, and historical records remain intact.
5. Restart the application and confirm migrations are idempotent (no duplicate columns, tables, or migration effects).
6. Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.
7. Test backup and restore using the application's database backup utilities before approving deployment.

Never test migrations against the only copy of a production database.

## Packaged executable on another computer

This cannot be truthfully marked complete from GitHub Actions or a developer machine alone. Build the executable using the project's actual packaging configuration, then test it on a separate clean Windows computer (or clean Windows VM) that does not have Python or the development environment installed.

Checklist:

- [ ] Confirm the executable and required bundled resources are present.
- [ ] Launch the app as a standard user (not Administrator).
- [ ] Confirm the database is created/read/written in the intended writable data location, not inside a read-only install directory.
- [ ] Confirm login, role permissions, enrollment workflow, and EAF release.
- [ ] Confirm backup and restore paths work on that computer.
- [ ] Confirm restart preserves data and the app reports missing/corrupt database files safely.
- [ ] Record Windows version, app build/commit, executable hash, tester, and results.

Do not distribute until the clean-machine test and the database backup/restore check pass. The repository's current packaging configuration and target Windows environment must be confirmed before selecting a build command.
