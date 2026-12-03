# Student Account Lifecycle

These are intentionally separate fields:

- `users.account_status`: `Active`, `Inactive`, or `Suspended`. Only Active accounts can sign in.
- `students.academic_status`: `Continuing`, `Graduated`, `Transferred`, `Leave of Absence`, or `Withdrawn`.

Graduated and transferred student records are retained. Their academic status prevents new enrollment requests, while account status independently controls login access. Deactivation is not deletion.

Student document uploads and document verification are not part of the enrollment workflow. Students do not upload files through the system. Existing legacy document records, if any, are retained and are not automatically deleted by this change.
