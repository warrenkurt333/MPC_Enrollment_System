# Critical Data Integrity

## Authoritative student record
The `students` row is the authoritative master record for student number, program, and year level. The linked `users` row is the login/account record (email, password, role, and account display name). Enrollment, subject, and section workflows must reference `student_record_id`, not create separate student identities. The legacy `students.program` text field remains for application compatibility but is validated against canonical `programs.program_code`.

## Protections
- Reject unknown student program codes and non-Student accounts in the student master table.
- Prevent duplicate student + curriculum subject + academic period assignments.
- Require section program and academic period to match the student's program and enrollment period.
- Declare foreign keys for enrollment subject approval headers/items on newly created schemas; legacy schemas receive equivalent insert/update guards without destructive table rebuilds. These cover enrollment, sender, section, student-subject, and curriculum-subject references.
- Preserve historical rows; no existing duplicate or inconsistent record is silently deleted.

## Legacy data
Duplicate subject assignments are not auto-deleted. Trigger-based prevention is installed immediately. A unique index is installed once the legacy table contains no duplicate groups. Reconcile existing duplicate groups before deployment.

Run focused tests with `python -m unittest Test_CriticalDataIntegrity -v`.
