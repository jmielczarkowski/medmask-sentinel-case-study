# Tester-feedback register

## TF-001 — Governed feedback-to-learning loop

- **Source:** QA tester (anonymous public attribution; consent to publish a personal name was not recorded).
- **Recorded:** 2026-08-26.
- **Need:** after a review, capture whether the agent helped, the issue category, potential impact, confidence, an optional short note, and backlog nomination.
- **Safety constraint:** one comment must never alter active thresholds, masks, routing, model weights, or policy versions.
- **Accepted workflow:** reviewer feedback → quarantine → independent senior adjudication → verified learning candidate → offline evaluation → existing QA and correction release gates → admin-only versioned promotion.
- **Implemented evidence:** `ProductionStore.submit_feedback`, `adjudicate_feedback`, `promote_learning_candidate`; local API routes; the **Learning backlog** UI; immutable event links; automated role, PHI, provenance, and promotion-gate tests.
- **Demonstration-data rule:** seeded records are visibly labelled “Seeded demo”; new browser records are labelled separately.
- **Status:** implemented locally in PROMPT-006. External deployment and online learning remain out of scope.
