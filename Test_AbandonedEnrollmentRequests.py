"""Tests for automatic abandonment of inactive enrollment requests."""
import sqlite3
import unittest
import BE_EnrollmentRequests as workflow

class AbandonedEnrollmentRequestTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("""CREATE TABLE enrollment_requests (
            request_id INTEGER PRIMARY KEY, status TEXT NOT NULL,
            submitted_at TEXT, last_activity_at TEXT)""")
        self.connection.executescript("""
            INSERT INTO enrollment_requests VALUES
            (1,'Pending Verification',datetime('now','-31 days'),datetime('now','-31 days')),
            (2,'For Correction',datetime('now','-40 days'),datetime('now','-29 days')),
            (3,'Pending Grades',datetime('now','-31 days'),datetime('now','-31 days')),
            (4,'Rejected',datetime('now','-90 days'),datetime('now','-90 days')),
            (5,'Subjects Assigned',datetime('now','-90 days'),datetime('now','-90 days')),
            (6,'Program Chair Verified',datetime('now','-31 days'),datetime('now','-31 days'));
        """)
    def tearDown(self): self.connection.close()
    def test_only_inactive_pre_assignment_requests_are_abandoned(self):
        changed=workflow._mark_abandoned_enrollment_requests(self.connection.cursor())
        self.connection.commit()
        self.assertEqual(changed,3)
        statuses=dict(self.connection.execute("SELECT request_id,status FROM enrollment_requests"))
        self.assertEqual(statuses,{1:"Abandoned",2:"For Correction",3:"Abandoned",4:"Rejected",5:"Subjects Assigned",6:"Abandoned"})
    def test_abandoned_requests_are_not_reprocessed(self):
        self.connection.execute("UPDATE enrollment_requests SET status='Abandoned' WHERE request_id=1")
        changed=workflow._mark_abandoned_enrollment_requests(self.connection.cursor())
        self.assertEqual(changed,2)

if __name__ == "__main__": unittest.main(verbosity=2)
