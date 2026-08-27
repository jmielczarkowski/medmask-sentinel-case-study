from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from medmask.production_store import (
    AuthorizationError,
    ConflictError,
    PrivacyBoundaryError,
    ProductionStore,
)


class ProductionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.store = ProductionStore(Path(self.temp.name) / "store.db")
        self.reviewer_id = self.store.create_user("reviewer@example.test", "Reviewer", "reviewer", "correct horse battery")
        self.senior_id = self.store.create_user("senior@example.test", "Senior", "senior_reviewer", "another correct horse")
        self.admin_id = self.store.create_user("admin@example.test", "Admin", "admin", "admin correct horse")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_sessions_roles_append_only_chain_and_concurrency(self) -> None:
        reviewer = self.store.authenticate("reviewer@example.test", "correct horse battery")
        self.assertIsNotNone(reviewer)
        assert reviewer is not None
        token = self.store.create_session(reviewer)
        self.assertEqual(self.store.principal_for_token(token), reviewer)
        first = self.store.append_event(reviewer, "CASE-1", "REVIEW", {"decision": "ACCEPT", "reason_code": "verified"}, 0)
        self.assertEqual(first["revision"], 1)
        with self.assertRaises(ConflictError):
            self.store.append_event(reviewer, "CASE-1", "REVIEW", {"decision": "ESCALATE"}, 0)
        with self.assertRaises(AuthorizationError):
            self.store.append_event(reviewer, "CASE-1", "ADJUDICATION", {"outcome": "UPHOLD"}, 1)
        senior = self.store.authenticate("senior@example.test", "another correct horse")
        assert senior is not None
        self.store.append_event(senior, "CASE-1", "ADJUDICATION", {"outcome": "UPHOLD"}, 1)
        self.assertTrue(self.store.verify_chain("CASE-1"))
        self.assertEqual(len(self.store.events(reviewer, "CASE-1")), 2)

    def test_phi_fields_are_rejected(self) -> None:
        reviewer = self.store.authenticate("reviewer@example.test", "correct horse battery")
        assert reviewer is not None
        with self.assertRaises(PrivacyBoundaryError):
            self.store.append_event(reviewer, "CASE-2", "REVIEW", {"decision": "ACCEPT", "patient_id": "123"}, 0)

    def _feedback_payload(self, reviewer_id: str) -> dict[str, object]:
        return {
            "review_event_id": "review-1",
            "reviewer_id": reviewer_id,
            "model_version": "model/1",
            "policy_version": "policy/1",
            "candidate_mask_version": "candidate-v1",
            "resulting_mask_version": "reviewer-mask-v2",
            "helpfulness": "partly",
            "issue_category": "boundary_incorrect",
            "potential_impact": "workflow_impacting",
            "reviewer_confidence": 0.9,
            "note": "Boundary explanation needs more detail.",
            "nominated_for_backlog": True,
        }

    def test_feedback_is_quarantined_append_only_and_requires_senior_adjudication(self) -> None:
        reviewer = self.store.authenticate("reviewer@example.test", "correct horse battery")
        senior = self.store.authenticate("senior@example.test", "another correct horse")
        assert reviewer is not None and senior is not None
        release_before = self.store.active_release()
        feedback = self.store.submit_feedback(reviewer, "CASE-F", self._feedback_payload(reviewer.user_id), 0)
        self.assertEqual(feedback["payload"]["feedback_state"], "awaiting_adjudication")
        self.assertEqual(self.store.active_release(), release_before)
        with self.assertRaises(AuthorizationError):
            self.store.adjudicate_feedback(reviewer, "CASE-F", feedback["id"], "verified", "Agreed", 1)
        events = self.store.adjudicate_feedback(senior, "CASE-F", feedback["id"], "verified", "Independently verified", 1)
        self.assertEqual([event["event_type"] for event in events], ["FEEDBACK_ADJUDICATED", "LEARNING_CANDIDATE_CREATED"])
        candidate = events[1]["payload"]
        self.assertEqual(candidate["feedback_event_id"], feedback["id"])
        self.assertEqual(candidate["review_event_id"], "review-1")
        self.assertEqual(candidate["model_version"], "model/1")
        self.assertEqual(candidate["policy_version"], "policy/1")
        self.assertEqual(candidate["candidate_mask_version"], "candidate-v1")
        self.assertEqual(candidate["resulting_mask_version"], "reviewer-mask-v2")
        self.assertEqual(self.store.active_release(), release_before)
        self.assertEqual(len(self.store.events(reviewer, "CASE-F")), 3)
        self.assertTrue(self.store.verify_chain("CASE-F"))

    def test_feedback_phi_and_promotion_gates(self) -> None:
        reviewer = self.store.authenticate("reviewer@example.test", "correct horse battery")
        senior = self.store.authenticate("senior@example.test", "another correct horse")
        admin = self.store.authenticate("admin@example.test", "admin correct horse")
        assert reviewer is not None and senior is not None and admin is not None
        unsafe = self._feedback_payload(reviewer.user_id)
        unsafe["context"] = {"patient_id": "123"}
        with self.assertRaises(PrivacyBoundaryError):
            self.store.submit_feedback(reviewer, "CASE-P", unsafe, 0)
        feedback = self.store.submit_feedback(reviewer, "CASE-P", self._feedback_payload(reviewer.user_id), 0)
        candidate = self.store.adjudicate_feedback(senior, "CASE-P", feedback["id"], "verified", "Verified", 1)[1]
        before = self.store.active_release()
        with self.assertRaises(AuthorizationError):
            self.store.promote_learning_candidate(admin, "CASE-P", candidate["id"], "model/2", "policy/2", False, 3)
        self.assertEqual(self.store.active_release(), before)
        promoted = self.store.promote_learning_candidate(admin, "CASE-P", candidate["id"], "model/2", "policy/2", True, 3)
        self.assertEqual(promoted["event_type"], "MODEL_OR_POLICY_PROMOTED")
        self.assertEqual(self.store.active_release()["model_version"], "model/2")


if __name__ == "__main__":
    unittest.main()
