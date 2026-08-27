from __future__ import annotations

import argparse
import http.server
import json
import socketserver
import sys
from functools import partial
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from medmask.production_store import AuthorizationError, ConflictError, PrivacyBoundaryError, ProductionStore


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    store: ProductionStore

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'")
        super().end_headers()

    def _json(self, status: int, value: object) -> None:
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 65_536:
            raise ValueError("JSON body must be between 1 and 65536 bytes")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("JSON object required")
        return value

    def _principal(self):
        authorization = self.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            raise AuthorizationError("Bearer session required")
        principal = self.store.principal_for_token(authorization.removeprefix("Bearer ").strip())
        if principal is None:
            raise AuthorizationError("Invalid or expired session")
        return principal

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._json(200, {"status": "ok", "storage": "sqlite-wal", "phi_storage": "blocked", "auth": "session-rbac"})
            return
        if parsed.path == "/api/me":
            try:
                principal = self._principal()
                self._json(200, {"user_id": principal.user_id, "role": principal.role, "display_name": principal.display_name})
            except AuthorizationError as error:
                self._json(401, {"error": str(error)})
            return
        if parsed.path == "/api/events":
            try:
                principal = self._principal()
                case_id = parse_qs(parsed.query).get("case_id", [""])[0]
                self._json(200, {"events": self.store.events(principal, case_id), "chain_valid": self.store.verify_chain(case_id)})
            except AuthorizationError as error:
                self._json(401, {"error": str(error)})
            return
        if parsed.path == "/api/learning-backlog":
            try:
                principal = self._principal()
                self._json(200, {"events": self.store.learning_backlog(principal), "active_release": self.store.active_release()})
            except AuthorizationError as error:
                self._json(401, {"error": str(error)})
            return
        if parsed.path == "/api/release":
            self._json(200, self.store.active_release())
            return
        super().do_GET()

    def do_POST(self) -> None:
        try:
            body = self._body()
            if self.path == "/api/session":
                principal = self.store.authenticate(str(body.get("email", "")), str(body.get("password", "")))
                if principal is None:
                    self._json(401, {"error": "Invalid credentials"})
                    return
                self._json(201, {"token": self.store.create_session(principal), "role": principal.role, "display_name": principal.display_name})
                return
            if self.path == "/api/events":
                principal = self._principal()
                event = self.store.append_event(
                    principal=principal,
                    case_id=str(body.get("case_id", "")),
                    event_type=str(body.get("event_type", "REVIEW")),
                    payload=dict(body.get("payload", {})),
                    expected_revision=int(body.get("expected_revision", 0)),
                )
                self._json(201, event)
                return
            if self.path == "/api/feedback":
                principal = self._principal()
                event = self.store.submit_feedback(
                    principal=principal,
                    case_id=str(body.get("case_id", "")),
                    payload=dict(body.get("payload", {})),
                    expected_revision=int(body.get("expected_revision", 0)),
                )
                self._json(201, event)
                return
            if self.path == "/api/feedback/adjudicate":
                principal = self._principal()
                events = self.store.adjudicate_feedback(
                    principal=principal,
                    case_id=str(body.get("case_id", "")),
                    feedback_event_id=str(body.get("feedback_event_id", "")),
                    outcome=str(body.get("outcome", "")),
                    rationale=str(body.get("rationale", "")),
                    expected_revision=int(body.get("expected_revision", 0)),
                )
                self._json(201, {"events": events, "active_release": self.store.active_release()})
                return
            if self.path == "/api/promotions":
                principal = self._principal()
                event = self.store.promote_learning_candidate(
                    principal=principal,
                    case_id=str(body.get("case_id", "")),
                    learning_candidate_event_id=str(body.get("learning_candidate_event_id", "")),
                    model_version=str(body.get("model_version", "")),
                    policy_version=str(body.get("policy_version", "")),
                    release_gates_passed=bool(body.get("release_gates_passed", False)),
                    expected_revision=int(body.get("expected_revision", 0)),
                )
                self._json(201, {"event": event, "active_release": self.store.active_release()})
                return
            self._json(404, {"error": "Not found"})
        except AuthorizationError as error:
            self._json(403, {"error": str(error)})
        except ConflictError as error:
            self._json(409, {"error": str(error)})
        except (PrivacyBoundaryError, ValueError, TypeError, json.JSONDecodeError) as error:
            self._json(400, {"error": str(error)})


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the MedMask Sentinel local demo")
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args()
    root = PROJECT_ROOT / "frontend"
    NoCacheHandler.store = ProductionStore(PROJECT_ROOT / "data" / "runtime" / "medmask.db")
    handler = partial(NoCacheHandler, directory=str(root))
    with socketserver.ThreadingTCPServer(("127.0.0.1", args.port), handler) as server:
        print(f"MedMask Sentinel: http://127.0.0.1:{args.port}/")
        print("Press Ctrl+C to stop.")
        server.serve_forever()


if __name__ == "__main__":
    main()
