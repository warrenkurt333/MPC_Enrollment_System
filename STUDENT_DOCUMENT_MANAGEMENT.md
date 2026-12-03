# Student Document Management and Account Lifecycle

## Student document workflow

1. An Admin creates document requirements from **Document Requirements**.
2. Requirements may apply to all students or be scoped to a program, year level, and academic period.
3. A student opens **My Documents** and uploads the applicable file.
4. The Registrar opens **Document Verification**, checks the file, and records one decision:
   - **Verified** — accepted.
   - **For Correction** — student must submit a replacement; remarks are required.
   - **Rejected** — submission is not accepted; remarks are required.
5. Each replacement is stored as a new version. Previous submissions and review history are retained.
6. Enrollment request submission is blocked until the latest version of every active required document for that student and academic period is Verified.

If the Admin has not configured any required documents for a student's scope, the document gate does not block enrollment. This avoids inventing MPC document requirements in code.

## File storage

- Allowed file types: PDF, PNG, JPG/JPEG.
- Maximum file size: 10 MB.
- The backend checks the file signature as well as its extension.
- Files are copied to a local application data folder, not committed to Git.
- Override the folder with the `MPES_DOCUMENT_STORAGE_DIR` environment variable.
- SQLite stores file metadata and the generated stored filename, not the document binary.
- The database and document storage folder must both be included in the institution's backup/restore procedure.
- The storage folder must be protected by Windows file permissions. This workflow does not include antivirus scanning or encrypted-at-rest storage.

## Account lifecycle

These are intentionally separate fields:

- `users.account_status`: `Active`, `Inactive`, or `Suspended`. Only Active accounts can sign in.
- `students.academic_status`: `Continuing`, `Graduated`, `Transferred`, `Leave of Absence`, or `Withdrawn`.

Graduated and transferred student records are retained. Their academic status prevents new enrollment requests, while account status independently controls login access. Deactivation is not deletion.

## Tests

Run the focused regression tests from the repository root:

```bash
python -m unittest Test_DocumentLifecycle -v
```

The tests cover version retention, correction remarks, registrar file access, cross-student access denial, separate lifecycle statuses, inactive login rejection, and the required-document enrollment gate.
