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


## Quality assurance execution record

### Automated test execution — 2026-12-03

The latest verified `main` commit at the time of this record was `057219b97b187eb176db49b166ab158e0669fc0e`.

| Test run | Scope | Expected result | Actual result |
|---|---|---|---|
| [Enrollment System Tests](https://github.com/warrenkurt333/MPC_Enrollment_System/actions/runs/47123864450) | Python compilation and `Test_DocumentLifecycle` | Compilation and tests pass | **PASS** — completed successfully |
| [MPES regression tests](https://github.com/warrenkurt333/MPC_Enrollment_System/actions/runs/47123864764) | Python compilation and discovery of all `Test_*.py` tests | Compilation and discovered tests pass | **PASS** — completed successfully |

The regression workflow runs `python -m unittest discover -v -p "Test_*.py"`; this is the repository's full discovered `Test_*.py` suite. Re-run it locally after pulling changes to verify the same result in the developer environment.

### Coverage and remaining execution

| QA area | Existing automated coverage / procedure | Expected result | Actual result / status |
|---|---|---|---|
| Enrollment status transitions | `Test_EnrollmentStatusTransitions.py` | Allowed transitions succeed; invalid skips and terminal-state changes are rejected | Automated suite passed in latest regression run |
| Valid and invalid enrollment scenarios | `Test_EnrollmentWorkflowScenarios.py` and related validation tests | Valid submissions persist; invalid submissions are rejected | Automated suite passed in latest regression run |
| Role-specific authorization | Role and account authorization regression tests across backend modules | Each operation is permitted only for the authorized active role and scope | Automated suite passed; manual sign-in with separate role accounts remains pending |
| Duplicate submissions | Enrollment workflow and database uniqueness tests | Repeated requests do not create duplicate records | Automated suite passed; repeated real UI button clicks remain pending |
| Database rollback after simulated failure | `Test_EnrollmentWorkflowScenarios.py` | Failed subject persistence leaves no partial enrollment request | Automated suite passed |
| Multiple users processing different records | Separate-connection duplicate/concurrency regression coverage and manual concurrency procedure above | Independent records remain isolated; conflicting writes do not overwrite newer state | Automated duplicate/concurrency checks passed where covered; simultaneous multi-session UI test remains pending |
| Missing data and closed enrollment periods | Enrollment scenario and validation tests | Invalid/missing data and closed-period submissions are rejected without partial writes | Automated suite passed |
| Student submission through EAF release | `Test_EAFReleaseStatus.py` plus the manual Student-to-EAF acceptance procedure above | EAF release updates assessment, enrollment, and request consistently | Focused EAF release regression passed; full UI end-to-end run remains pending |
| Test result recording | This execution record and linked workflow runs | Expected and actual outcomes are recorded with commit and run links | Recorded for automated runs; manual test evidence must be added when performed |

### Manual QA evidence log

Do not mark a manual scenario as passed until it has been executed against a disposable test database. For every manual run, record:

- Test case and scenario identifier.
- Date, tester, application commit/build, and test database copy.
- Test accounts/roles used (use test accounts only; never record passwords).
- Preconditions and exact actions performed.
- Expected result and actual result.
- Pass/fail, defect reference, and retest result.

Manual scenarios still requiring execution include separate-account role walkthroughs, rapid repeated UI clicks, two-session processing of different records, true simultaneous submissions/updates, and the complete Student-to-EAF user-interface journey. GitHub Actions success does not establish that these manual scenarios have passed.

## ENR-001 to ENR-060 scenario-ID checks

Run the focused scenario-ID runner:

```bash
python -m unittest Test_ENR_60_Scenarios -v
python -m pytest -q Test_ENR_60_Scenarios.py
```

The runner reports a separate test result for each ENR ID. Automated cases re-execute the corresponding isolated backend unittest assertions. A passing result therefore verifies the mapped backend behavior; it does not prove that the full CustomTkinter screen flow, visible wording, layout, or user interaction was manually accepted.

Two cases are intentionally skipped by automated CI and require manual verification:

- **ENR-005:** Confirm the actual Student GUI explains the Irregular classification rule and Registrar academic-history review.
- **ENR-060:** Open or export a released EAF and confirm that the actual PDF preview/file is generated and contains the correct student, academic period, accepted subjects, and assessment details.

Record the tester, date, application commit, test database, and actual result when completing these GUI/PDF checks. Do not mark a skipped case as passed until its manual verification is complete.
