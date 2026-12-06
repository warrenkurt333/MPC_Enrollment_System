"""Scenario-ID runner for the 60 enrollment acceptance scenarios.

Each automated ENR case re-runs an existing isolated unittest case that asserts
against the real backend workflow. This provides an ENR-ID-specific CI result;
it does not claim to exercise CustomTkinter screens or PDF rendering.

ENR-005 (student-facing irregular-classification explanation) and ENR-060
(actual PDF preview/export) require manual GUI verification and are skipped.
"""
import unittest

from Test_EnrollmentWorkflowScenarios import (
    StudentEnrollmentSubmissionScenarioTests,
    RegistrarRequestReviewScenarioTests,
)
from Test_EnrollmentControl import EnrollmentControlTests
from Test_EnrollmentStudentContext import (
    StudentEnrollmentContextReadTests,
    StudentEnrollmentCorrectionReadTests,
)
from Test_StudentEnrollmentCorrection import StudentEnrollmentCorrectionTests
from Test_RegistrarEnrollmentRequestQueries import RegistrarEnrollmentRequestQueryTests
from Test_PreviousGradeAndProgramChairWorkflow import PreviousGradeWorkflowTests
from Test_PreviousGradeDrop import PreviousGradeDropTests
from Test_PendingGradesQueue import PendingGradesTests
from Test_EnrollmentRequestReadAccess import EnrollmentRequestReadAccessTests
from Test_EnrollmentStatusTransitions import EnrollmentStatusTransitionTests
from Test_ProgramChairVerification import ProgramChairVerificationAuthorizationTests
from Test_ProgramChairSelectionValidation import ProgramChairSelectionValidationTests
from Test_ProgramChairSections import ProgramChairSectionYearValidationTests
from Test_ProgramChairRecords import ProgramChairEnrollmentSectionYearTests
from Test_ProgramChairSectionManagement import ProgramChairSectionManagementTests
from Test_ProgramChairEnrollmentEdit import ProgramChairEnrollmentEditTests
from Test_StudentSubjectApproval import StudentSubjectApprovalTests
from Test_EAFReleaseStatus import EAFReleaseStatusTests
from Test_EAFRegistrarReadWorkflow import EAFRegistrarReadWorkflowTests
from Test_EAFReadAccess import EAFValidationAndReadAccessTests


# A scenario may map to multiple existing tests when its expected behavior
# requires more than one backend assertion. Every mapped test is run with its
# own unittest fixture and isolated database.
SCENARIO_CASES = {
    "ENR-001": [
        (StudentEnrollmentSubmissionScenarioTests, "test_student_cannot_submit_when_enrollment_is_closed"),
    ],
    "ENR-002": [
        (EnrollmentControlTests, "test_admin_can_open_enrollment_for_selected_year_levels"),
        (StudentEnrollmentSubmissionScenarioTests, "test_successful_irregular_submission_stores_legacy_type_and_classification"),
    ],
    "ENR-003": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_year_level_not_open_for_student"),
    ],
    "ENR-004": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_classification_with_missing_earlier_subjects"),
    ],
    "ENR-005": None,  # Student-facing explanation text requires GUI verification.
    "ENR-006": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_missing_current_academic_period"),
    ],
    "ENR-007": [
        (StudentEnrollmentContextReadTests, "test_loads_previous_enrollment_type_and_subjects"),
    ],
    "ENR-008": [
        (StudentEnrollmentSubmissionScenarioTests, "test_accepts_legacy_school_year_field"),
    ],
    "ENR-009": [
        (StudentEnrollmentCorrectionTests, "test_resubmission_preserves_previous_subjects_and_accepts_additional_history"),
    ],
    "ENR-010": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_unknown_student_type_before_opening_database"),
    ],
    "ENR-011": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_non_list_subject_entries"),
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_non_dictionary_subject_entry"),
        (StudentEnrollmentCorrectionTests, "test_resubmission_rejects_duplicate_missing_and_invalid_previous_subject_entries"),
    ],
    "ENR-012": [
        (StudentEnrollmentSubmissionScenarioTests, "test_successful_irregular_submission_stores_legacy_type_and_classification"),
    ],
    "ENR-013": [
        (StudentEnrollmentSubmissionScenarioTests, "test_student_cannot_submit_a_duplicate_request"),
        (EnrollmentStatusTransitionTests, "test_database_blocks_duplicate_request_for_same_student_period"),
    ],
    "ENR-014": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejects_inactive_account"),
    ],
    "ENR-015": [
        (StudentEnrollmentCorrectionReadTests, "test_student_request_status_returns_current_request_and_handles_missing_context"),
    ],
    "ENR-016": [
        (RegistrarRequestReviewScenarioTests, "test_registrar_cannot_review_request_outside_assigned_scope"),
        (RegistrarEnrollmentRequestQueryTests, "test_registrar_without_assignment_cannot_list_enrollment_requests"),
    ],
    "ENR-017": [
        (RegistrarEnrollmentRequestQueryTests, "test_request_details_include_enrollment_and_subject_information"),
    ],
    "ENR-018": [
        (RegistrarRequestReviewScenarioTests, "test_registrar_can_return_request_for_correction"),
    ],
    "ENR-019": [
        (StudentEnrollmentCorrectionReadTests, "test_loads_saved_subject_entries_for_correction"),
    ],
    "ENR-020": [
        (StudentEnrollmentCorrectionTests, "test_resubmission_updates_same_request_and_archives_previous_revision"),
    ],
    "ENR-021": [
        (StudentEnrollmentCorrectionTests, "test_resubmission_rejects_duplicate_missing_and_invalid_previous_subject_entries"),
        (StudentEnrollmentCorrectionTests, "test_rejected_request_cannot_be_resubmitted_as_a_correction"),
    ],
    "ENR-022": [
        (RegistrarRequestReviewScenarioTests, "test_registrar_can_reject_request_with_reason"),
    ],
    "ENR-023": [
        (StudentEnrollmentSubmissionScenarioTests, "test_rejected_request_cannot_be_resubmitted"),
        (EnrollmentStatusTransitionTests, "test_rejected_request_is_terminal"),
    ],
    "ENR-024": [
        (RegistrarRequestReviewScenarioTests, "test_registrar_cannot_review_request_outside_assigned_scope"),
        (RegistrarEnrollmentRequestQueryTests, "test_request_details_respect_registrar_assignment"),
    ],
    "ENR-025": [
        (PendingGradesTests, "test_partial_grade_keeps_request_in_pending_grades"),
        (PreviousGradeWorkflowTests, "test_registrar_previous_grade_queue_enforces_role_and_filters_assigned_rows"),
    ],
    "ENR-026": [
        (PreviousGradeWorkflowTests, "test_saves_partial_grades_and_keeps_request_pending"),
    ],
    "ENR-027": [
        (PreviousGradeWorkflowTests, "test_rejects_invalid_grade"),
    ],
    "ENR-028": [
        (PreviousGradeDropTests, "test_encoded_drop_can_be_replaced_with_any_approved_grade"),
    ],
    "ENR-029": [
        (PreviousGradeWorkflowTests, "test_all_grades_advance_request_to_program_chair"),
    ],
    "ENR-030": [
        (PreviousGradeWorkflowTests, "test_saves_partial_grades_and_keeps_request_pending"),
        (PendingGradesTests, "test_partial_grade_keeps_request_in_pending_grades"),
    ],
    "ENR-031": [
        (EnrollmentRequestReadAccessTests, "test_student_history_returns_grade_and_release_fields"),
        (EnrollmentRequestReadAccessTests, "test_admin_can_read_request_grade_subjects"),
    ],
    "ENR-032": [
        (PreviousGradeWorkflowTests, "test_program_chair_queue_lists_matching_program_requests"),
    ],
    "ENR-033": [
        (PreviousGradeWorkflowTests, "test_program_chair_verification_rejects_other_program"),
        (ProgramChairVerificationAuthorizationTests, "test_chair_cannot_verify_student_outside_assigned_program"),
    ],
    "ENR-034": [
        (EnrollmentRequestReadAccessTests, "test_program_chair_can_read_subjects_in_assigned_program"),
    ],
    "ENR-035": [
        (PreviousGradeWorkflowTests, "test_program_chair_verification_updates_status_and_audit_fields"),
        (ProgramChairVerificationAuthorizationTests, "test_chair_can_verify_request_in_assigned_program"),
    ],
    "ENR-036": [
        (PreviousGradeWorkflowTests, "test_program_chair_verification_rejects_request_not_ready"),
        (ProgramChairVerificationAuthorizationTests, "test_request_not_ready_for_verification_is_rejected"),
    ],
    "ENR-037": [
        (PreviousGradeWorkflowTests, "test_program_chair_verification_is_idempotent"),
        (ProgramChairVerificationAuthorizationTests, "test_repeated_verification_is_idempotent_and_preserves_audit"),
    ],
    "ENR-038": [
        (ProgramChairSelectionValidationTests, "test_preview_returns_sorted_distinct_semester_grade_and_rule_warnings"),
        (ProgramChairSelectionValidationTests, "test_save_student_enrollment_requires_verified_request_and_prevents_duplicates"),
    ],
    "ENR-039": [
        (ProgramChairSelectionValidationTests, "test_subject_selection_returns_selected_subjects_and_total_units"),
        (ProgramChairEnrollmentEditTests, "test_updates_subjects_and_section_together"),
    ],
    "ENR-040": [
        (ProgramChairEnrollmentSectionYearTests, "test_section_update_rejects_section_outside_current_program_period"),
        (ProgramChairSectionManagementTests, "test_assign_student_rejects_section_outside_chair_program"),
    ],
    "ENR-041": [
        (ProgramChairSectionYearValidationTests, "test_assignment_rejects_student_from_different_year_level"),
        (ProgramChairEnrollmentSectionYearTests, "test_section_update_rejects_wrong_year_level"),
    ],
    "ENR-042": [
        (ProgramChairSectionYearValidationTests, "test_assignment_accepts_matching_year_level_alias"),
        (ProgramChairEnrollmentSectionYearTests, "test_section_update_accepts_matching_year_level_alias"),
    ],
    "ENR-043": [
        (ProgramChairSectionManagementTests, "test_assign_student_rejects_student_already_assigned_in_period"),
        (ProgramChairSectionYearValidationTests, "test_section_assignment_duplicate_and_database_error_paths"),
    ],
    "ENR-044": [
        (ProgramChairEnrollmentSectionYearTests, "test_section_update_is_locked_after_student_approval_is_sent"),
        (ProgramChairSectionManagementTests, "test_assign_student_is_locked_after_student_approval_is_sent"),
    ],
    "ENR-045": [
        (StudentSubjectApprovalTests, "test_chair_can_send_subjects_for_approval"),
    ],
    "ENR-046": [
        (StudentSubjectApprovalTests, "test_student_sees_only_their_own_pending_approval"),
    ],
    "ENR-047": [
        (StudentSubjectApprovalTests, "test_student_submission_persists_accept_and_reject"),
    ],
    "ENR-048": [
        (StudentSubjectApprovalTests, "test_student_cannot_submit_incomplete_decision_list"),
    ],
    "ENR-049": [
        (StudentSubjectApprovalTests, "test_student_cannot_submit_all_rejected"),
    ],
    "ENR-050": [
        (StudentSubjectApprovalTests, "test_student_cannot_submit_decisions_more_than_once"),
    ],
    "ENR-051": [
        (EAFRegistrarReadWorkflowTests, "test_registrar_queue_includes_only_assessment_enrollments_with_accepted_subjects"),
    ],
    "ENR-052": [
        (EAFReleaseStatusTests, "test_eaf_draft_rejects_missing_linked_request_and_missing_accepted_subjects"),
        (EAFReleaseStatusTests, "test_eaf_release_rejects_access_denied_and_request_not_ready"),
    ],
    "ENR-053": [
        (EAFReleaseStatusTests, "test_eaf_draft_can_be_saved_while_request_is_subjects_assigned"),
    ],
    "ENR-054": [
        (EAFReleaseStatusTests, "test_eaf_draft_can_be_saved_while_request_is_subjects_assigned"),
        (EAFRegistrarReadWorkflowTests, "test_eaf_details_returns_subjects_fee_items_and_section"),
    ],
    "ENR-055": [
        (EAFReleaseStatusTests, "test_eaf_draft_rejects_invalid_fee_item_shapes_and_amounts"),
        (EAFValidationAndReadAccessTests, "test_money_rejects_invalid_negative_and_non_finite_values"),
    ],
    "ENR-056": [
        (EAFReleaseStatusTests, "test_eaf_draft_rejects_upon_enrollment_above_total_assessment"),
    ],
    "ENR-057": [
        (EAFReleaseStatusTests, "test_eaf_release_completes_subjects_assigned_request_automatically"),
    ],
    "ENR-058": [
        (EAFReleaseStatusTests, "test_eaf_draft_cannot_modify_a_released_assessment"),
    ],
    "ENR-059": [
        (EAFRegistrarReadWorkflowTests, "test_student_can_read_latest_released_eaf_with_subjects_and_fees"),
        (EAFValidationAndReadAccessTests, "test_student_recent_released_eafs_returns_only_released_enrollments"),
    ],
    "ENR-060": None,  # Real PDF preview/export requires GUI or PDF-file verification.
}


class TestENR60Scenarios(unittest.TestCase):
    """Expose one separately reported CI test for every ENR scenario ID."""

    def _run_existing_assertions(self, scenario_id, case_class, method_name):
        case = case_class(method_name)
        result = unittest.TestResult()
        case.run(result)

        details = []
        details.extend(
            f"FAIL: {test.id()}\n{traceback}"
            for test, traceback in result.failures
        )
        details.extend(
            f"ERROR: {test.id()}\n{traceback}"
            for test, traceback in result.errors
        )
        details.extend(
            f"SKIP: {test.id()} — {reason}"
            for test, reason in result.skipped
        )

        self.assertEqual(
            result.testsRun,
            1,
            f"{scenario_id}: expected one underlying test execution; got {result.testsRun}.",
        )
        self.assertFalse(
            result.failures or result.errors or result.skipped,
            f"{scenario_id} failed underlying assertion(s):\n" + "\n".join(details),
        )


def _scenario_test(scenario_id, mapped_cases):
    def run_scenario(self):
        if mapped_cases is None:
            self.skipTest(
                f"{scenario_id} requires live CustomTkinter/PDF verification; "
                "a backend unit test cannot prove the visible UI/export result."
            )
        for case_class, method_name in mapped_cases:
            self._run_existing_assertions(scenario_id, case_class, method_name)

    run_scenario.__name__ = f"test_{scenario_id.replace('-', '_')}"
    run_scenario.__doc__ = (
        f"{scenario_id}: execute the corresponding isolated backend assertions."
    )
    return run_scenario


for _scenario_id, _mapped_cases in SCENARIO_CASES.items():
    setattr(
        TestENR60Scenarios,
        f"test_{_scenario_id.replace('-', '_')}",
        _scenario_test(_scenario_id, _mapped_cases),
    )
