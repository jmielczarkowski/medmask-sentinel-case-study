from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator


ROLES = {"reviewer", "senior_reviewer", "admin"}
PHI_KEYS = {"patient", "patient_id", "name", "dob", "birth_date", "mrn", "email", "phone", "address"}
DECISIONS = {"ACCEPT", "REPLACE", "ESCALATE", "SECOND_OPINION", "UPHOLD", "OVERTURN", "INCONCLUSIVE"}
FEEDBACK_HELPFULNESS = {"yes", "partly", "no"}
FEEDBACK_CATEGORIES = {
    "boundary_incorrect", "missing_region", "false_additional_region", "incorrect_triage_decision",
    "unsafe_correction_proposal", "unclear_explanation", "workflow_usability_problem", "other",
}
FEEDBACK_IMPACTS = {"low", "workflow_impacting", "potential_safety_concern"}
FEEDBACK_OUTCOMES = {"verified", "rejected", "inconclusive"}
SENIOR_EVENT_TYPES = {"ADJUDICATION", "FEEDBACK_ADJUDICATED", "LEARNING_CANDIDATE_CREATED", "LEARNING_CANDIDATE_REJECTED"}
ADMIN_EVENT_TYPES = {"MODEL_OR_POLICY_PROMOTED"}
ACTIVE_MODEL_VERSION = "lraspp-mobilenetv3-imagenet-kvasir-domain-adapt/1.1"
ACTIVE_POLICY_VERSION = "calibrated-logistic-policy/1.1"


class AuthorizationError(PermissionError):
    pass


class ConflictError(RuntimeError):
    pass


class PrivacyBoundaryError(ValueError):
    pass


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str
    display_name: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _reject_phi(value: Any, path: str = "payload") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).strip().lower()
            if normalized in PHI_KEYS:
                raise PrivacyBoundaryError(f"PHI-like field is not allowed at {path}.{key}")
            _reject_phi(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_phi(item, f"{path}[{index}]")


class ProductionStore:
    """Local durable control plane; stores identifiers and audit metadata, never images or PHI."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users(
                    id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
                    role TEXT NOT NULL, password_salt BLOB NOT NULL, password_hash BLOB NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions(
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS case_state(
                    case_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, last_event_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events(
                    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, actor_id TEXT NOT NULL REFERENCES users(id),
                    event_type TEXT NOT NULL, revision INTEGER NOT NULL, payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL,
                    UNIQUE(case_id, revision)
                );
                CREATE INDEX IF NOT EXISTS audit_case_created ON audit_events(case_id, created_at);
                CREATE TABLE IF NOT EXISTS release_state(
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1), model_version TEXT NOT NULL,
                    policy_version TEXT NOT NULL, promoted_event_id TEXT, updated_at TEXT NOT NULL
                );
                INSERT OR IGNORE INTO release_state VALUES(1,
                    'lraspp-mobilenetv3-imagenet-kvasir-domain-adapt/1.1',
                    'calibrated-logistic-policy/1.1', NULL, CURRENT_TIMESTAMP);
                """
            )

    @staticmethod
    def _password_hash(password: str, salt: bytes) -> bytes:
        if len(password) < 12:
            raise ValueError("Passwords must contain at least 12 characters")
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)

    def create_user(self, email: str, display_name: str, role: str, password: str) -> str:
        if role not in ROLES:
            raise ValueError("Unknown role")
        salt = secrets.token_bytes(16)
        password_hash = self._password_hash(password, salt)
        user_id = f"usr_{secrets.token_hex(8)}"
        with self._connect() as db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,?,?,1,?)",
                (user_id, email.strip().lower(), display_name.strip(), role, salt, password_hash, _utc_now()),
            )
        return user_id

    def authenticate(self, email: str, password: str) -> Principal | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM users WHERE email=? AND active=1", (email.strip().lower(),)).fetchone()
        if row is None:
            return None
        candidate = self._password_hash(password, bytes(row["password_salt"]))
        if not hmac.compare_digest(candidate, bytes(row["password_hash"])):
            return None
        return Principal(str(row["id"]), str(row["role"]), str(row["display_name"]))

    def create_session(self, principal: Principal, hours: int = 8) -> str:
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires = datetime.now(timezone.utc) + timedelta(hours=min(24, max(1, hours)))
        with self._connect() as db:
            db.execute(
                "INSERT INTO sessions VALUES(?,?,?,?)",
                (token_hash, principal.user_id, _utc_now(), expires.isoformat()),
            )
        return token

    def principal_for_token(self, token: str) -> Principal | None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._connect() as db:
            row = db.execute(
                "SELECT u.id,u.role,u.display_name,s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=? AND u.active=1",
                (token_hash,),
            ).fetchone()
        if row is None or datetime.fromisoformat(str(row["expires_at"])) <= datetime.now(timezone.utc):
            return None
        return Principal(str(row["id"]), str(row["role"]), str(row["display_name"]))

    def append_event(
        self,
        principal: Principal,
        case_id: str,
        event_type: str,
        payload: dict[str, Any],
        expected_revision: int,
    ) -> dict[str, Any]:
        if principal.role not in ROLES:
            raise AuthorizationError("Role cannot write audit events")
        if event_type in SENIOR_EVENT_TYPES and principal.role not in {"senior_reviewer", "admin"}:
            raise AuthorizationError("Senior reviewer role required")
        if event_type in ADMIN_EVENT_TYPES and principal.role != "admin":
            raise AuthorizationError("Admin role required")
        _reject_phi(payload)
        decision = payload.get("decision") or (payload.get("outcome") if event_type == "ADJUDICATION" else None)
        if decision is not None and decision not in DECISIONS:
            raise ValueError("Unknown review decision")
        safe_case_id = case_id.strip()
        if not safe_case_id or len(safe_case_id) > 128:
            raise ValueError("Invalid case identifier")
        created_at = _utc_now()
        event_id = f"evt_{secrets.token_hex(12)}"
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT revision,last_event_hash FROM case_state WHERE case_id=?", (safe_case_id,)).fetchone()
            current_revision = int(state["revision"]) if state else 0
            previous_hash = str(state["last_event_hash"]) if state else "GENESIS"
            if current_revision != expected_revision:
                raise ConflictError(f"Stale revision: expected {expected_revision}, current {current_revision}")
            revision = current_revision + 1
            body = {
                "id": event_id, "case_id": safe_case_id, "actor_id": principal.user_id,
                "event_type": event_type, "revision": revision, "payload": payload,
                "previous_hash": previous_hash, "created_at": created_at,
            }
            event_hash = hashlib.sha256(_canonical(body).encode()).hexdigest()
            db.execute(
                "INSERT INTO audit_events VALUES(?,?,?,?,?,?,?,?,?)",
                (event_id, safe_case_id, principal.user_id, event_type, revision, _canonical(payload), previous_hash, event_hash, created_at),
            )
            db.execute(
                "INSERT INTO case_state VALUES(?,?,?) ON CONFLICT(case_id) DO UPDATE SET revision=excluded.revision,last_event_hash=excluded.last_event_hash",
                (safe_case_id, revision, event_hash),
            )
        return {**body, "event_hash": event_hash}

    def submit_feedback(
        self,
        principal: Principal,
        case_id: str,
        payload: dict[str, Any],
        expected_revision: int,
    ) -> dict[str, Any]:
        """Quarantine reviewer feedback as immutable evidence; never changes the active release."""
        required = {
            "review_event_id", "reviewer_id", "model_version", "policy_version", "candidate_mask_version",
            "resulting_mask_version", "helpfulness", "issue_category", "potential_impact", "reviewer_confidence",
            "nominated_for_backlog",
        }
        missing = sorted(required - payload.keys())
        if missing:
            raise ValueError(f"Missing feedback fields: {', '.join(missing)}")
        if str(payload["reviewer_id"]) != principal.user_id:
            raise AuthorizationError("Feedback reviewer must match the authenticated principal")
        if payload["helpfulness"] not in FEEDBACK_HELPFULNESS:
            raise ValueError("Unknown helpfulness value")
        if payload["issue_category"] not in FEEDBACK_CATEGORIES:
            raise ValueError("Unknown feedback issue category")
        if payload["potential_impact"] not in FEEDBACK_IMPACTS:
            raise ValueError("Unknown feedback impact")
        confidence = float(payload["reviewer_confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError("Reviewer confidence must be between 0 and 1")
        note = str(payload.get("note", "")).strip()
        if len(note) > 500:
            raise ValueError("Feedback note must not exceed 500 characters")
        quarantined = {
            **payload,
            "reviewer_confidence": confidence,
            "note": note,
            "nominated_for_backlog": bool(payload["nominated_for_backlog"]),
            "feedback_state": "awaiting_adjudication",
            "learning_effect": "none_until_independently_adjudicated_and_offline_evaluated",
        }
        return self.append_event(principal, case_id, "FEEDBACK_SUBMITTED", quarantined, expected_revision)

    def adjudicate_feedback(
        self,
        principal: Principal,
        case_id: str,
        feedback_event_id: str,
        outcome: str,
        rationale: str,
        expected_revision: int,
    ) -> list[dict[str, Any]]:
        if principal.role not in {"senior_reviewer", "admin"}:
            raise AuthorizationError("Senior reviewer role required")
        if outcome not in FEEDBACK_OUTCOMES:
            raise ValueError("Unknown feedback adjudication outcome")
        if not rationale.strip() or len(rationale.strip()) > 500:
            raise ValueError("Adjudication rationale must contain 1 to 500 characters")
        feedback = self._event(feedback_event_id)
        if feedback is None or feedback["event_type"] != "FEEDBACK_SUBMITTED" or feedback["case_id"] != case_id:
            raise ValueError("Originating feedback event was not found")
        with self._connect() as db:
            existing = db.execute(
                "SELECT 1 FROM audit_events WHERE case_id=? AND event_type='FEEDBACK_ADJUDICATED' "
                "AND json_extract(payload_json, '$.feedback_event_id')=?",
                (case_id, feedback_event_id),
            ).fetchone()
        if existing:
            raise ConflictError("Feedback has already been adjudicated")
        source = json.loads(str(feedback["payload_json"]))
        adjudication = self.append_event(
            principal,
            case_id,
            "FEEDBACK_ADJUDICATED",
            {"feedback_event_id": feedback_event_id, "outcome": outcome, "rationale": rationale.strip()},
            expected_revision,
        )
        candidate_id = f"lc_{secrets.token_hex(10)}"
        linked_payload = {
            "learning_candidate_id": candidate_id,
            "feedback_event_id": feedback_event_id,
            "feedback_adjudication_event_id": adjudication["id"],
            "review_event_id": source["review_event_id"],
            "model_version": source["model_version"],
            "policy_version": source["policy_version"],
            "candidate_mask_version": source["candidate_mask_version"],
            "resulting_mask_version": source["resulting_mask_version"],
            "issue_category": source["issue_category"],
            "offline_evaluation_status": "not_started",
            "promotion_status": "not_eligible_until_release_gates_pass",
        }
        if outcome == "verified":
            linked = self.append_event(principal, case_id, "LEARNING_CANDIDATE_CREATED", linked_payload, expected_revision + 1)
        else:
            linked = self.append_event(
                principal,
                case_id,
                "LEARNING_CANDIDATE_REJECTED",
                {**linked_payload, "rejection_outcome": outcome},
                expected_revision + 1,
            )
        return [adjudication, linked]

    def active_release(self) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM release_state WHERE singleton=1").fetchone()
        assert row is not None
        return dict(row)

    def promote_learning_candidate(
        self,
        principal: Principal,
        case_id: str,
        learning_candidate_event_id: str,
        model_version: str,
        policy_version: str,
        release_gates_passed: bool,
        expected_revision: int,
    ) -> dict[str, Any]:
        if principal.role != "admin":
            raise AuthorizationError("Admin role required")
        candidate = self._event(learning_candidate_event_id)
        if candidate is None or candidate["event_type"] != "LEARNING_CANDIDATE_CREATED":
            raise ValueError("Verified learning candidate was not found")
        if not release_gates_passed:
            raise AuthorizationError("Offline QA and correction release gates must pass before promotion")
        event = self.append_event(
            principal,
            case_id,
            "MODEL_OR_POLICY_PROMOTED",
            {
                "learning_candidate_event_id": learning_candidate_event_id,
                "model_version": model_version,
                "policy_version": policy_version,
                "release_gates_passed": True,
            },
            expected_revision,
        )
        with self._connect() as db:
            db.execute(
                "UPDATE release_state SET model_version=?,policy_version=?,promoted_event_id=?,updated_at=? WHERE singleton=1",
                (model_version, policy_version, event["id"], _utc_now()),
            )
        return event

    def learning_backlog(self, principal: Principal) -> list[dict[str, Any]]:
        if principal.role not in ROLES:
            raise AuthorizationError("Role cannot read learning backlog")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM audit_events WHERE event_type IN "
                "('FEEDBACK_SUBMITTED','FEEDBACK_ADJUDICATED','LEARNING_CANDIDATE_CREATED','LEARNING_CANDIDATE_REJECTED','MODEL_OR_POLICY_PROMOTED') "
                "ORDER BY created_at,revision"
            ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def _event(self, event_id: str) -> sqlite3.Row | None:
        with self._connect() as db:
            return db.execute("SELECT * FROM audit_events WHERE id=?", (event_id,)).fetchone()

    def events(self, principal: Principal, case_id: str) -> list[dict[str, Any]]:
        if principal.role not in ROLES:
            raise AuthorizationError("Role cannot read audit events")
        with self._connect() as db:
            rows = db.execute("SELECT * FROM audit_events WHERE case_id=? ORDER BY revision", (case_id,)).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def verify_chain(self, case_id: str) -> bool:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM audit_events WHERE case_id=? ORDER BY revision", (case_id,)).fetchall()
        previous_hash = "GENESIS"
        for row in rows:
            body = {
                "id": row["id"], "case_id": row["case_id"], "actor_id": row["actor_id"],
                "event_type": row["event_type"], "revision": row["revision"],
                "payload": json.loads(row["payload_json"]), "previous_hash": row["previous_hash"],
                "created_at": row["created_at"],
            }
            if row["previous_hash"] != previous_hash or hashlib.sha256(_canonical(body).encode()).hexdigest() != row["event_hash"]:
                return False
            previous_hash = str(row["event_hash"])
        return True
