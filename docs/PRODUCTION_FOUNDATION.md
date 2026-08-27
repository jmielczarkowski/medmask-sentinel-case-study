# Local production foundation

The prototype now includes a durable local control plane in `medmask.production_store` and JSON endpoints in `scripts/serve_demo.py`. It is a production-oriented seam, not a production or clinical deployment.

## Implemented controls

- SQLite WAL storage with a five-second busy timeout for concurrent local requests.
- PBKDF2-SHA256 password hashing with per-user random salts; plaintext passwords are never stored.
- Random session tokens with only SHA-256 token hashes persisted and an eight-hour default expiry.
- Reviewer, senior-reviewer, and administrator roles. Adjudication writes require a senior reviewer or administrator.
- Governed feedback events: submission is quarantined, adjudication requires a senior reviewer/admin, and promotion requires an administrator plus passed offline release gates.
- Optimistic concurrency through per-case expected revisions; stale writes return HTTP 409.
- Append-only audit events with a per-case SHA-256 hash chain and verification endpoint response.
- A PHI storage boundary that rejects common patient-identifying field names recursively.
- Security response headers, a 64 KiB JSON body limit, local-only binding, and no-cache responses.

## Initialize a user

```powershell
python -m scripts.init_demo_store reviewer@example.test "Demo Reviewer" --role reviewer
```

The command prompts for a password and does not accept or write one on the command line. Runtime databases live under ignored `data/runtime/`.

## API surface

- `GET /api/health`
- `POST /api/session`
- `GET /api/me`
- `GET /api/events?case_id=...`
- `POST /api/events`
- `GET /api/release`
- `GET /api/learning-backlog`
- `POST /api/feedback`
- `POST /api/feedback/adjudicate`
- `POST /api/promotions`

Feedback-specific methods validate enumerations, provenance, note length, roles, and immutable links. `MODEL_OR_POLICY_PROMOTED` is admin-only and requires a verified learning candidate plus an explicit passed-release-gates assertion. The browser demo labels seeded and newly recorded learning records separately; the API is the durable seam for a future authenticated UI.

## Still required before real deployment

Enterprise identity federation, TLS termination, managed secrets, encrypted backups, row-level tenant isolation, formal retention/deletion policy, malware scanning, observability, disaster recovery, threat modeling, penetration testing, validation under the applicable quality system, and institution-specific privacy/regulatory approval remain external requirements.
