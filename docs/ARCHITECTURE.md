# Architecture and data flow

## Upstream black-box contract and safety boundary

The external integration contract is:

```text
original medical image + final binary candidate mask -> MedMask Sentinel
```

No upstream logits, confidence map, uncertainty output, internal feature, model weight, or model architecture is required. The independent mask and its confidence are Sentinel-owned tool outputs, not inputs requested from the upstream segmentation system.

The core contract is `medmask.qa.analyze_case(case_id, image, candidate, independent, independent_confidence, policy)`. It deliberately has no reference-mask or ground-truth parameter. `tests/test_qa.py` asserts that this remains true.

```text
Kvasir images ────────────────┐
                             ├─ train split ─> LR-ASPP second opinion
Reference masks ─────────────┘
Reference masks ─> calibration split ─> second-opinion threshold + risk policy
Reference masks ─> seeded corruptions ─> candidate masks

At inference (reference absent):
upstream image + binary candidate ─> validator ─> geometry
                                   ─> Sentinel-owned independent mask
                  ─> disagreement analyzer ─> explicit risk policy
                  ─> AUTO_ACCEPT | PROPOSE_CORRECTION | HUMAN_REVIEW
                  ─> audit event

After inference only:
decision + candidate + optional correction + test reference ─> offline metrics
```

## Specialized tools

1. **Input Validator** checks rank, dimensions, compatibility, and empty content. Empty masks short-circuit the expensive path and route to review.
2. **Mask Geometry Inspector** calculates area ratio, connected components, fragmentation, border contact, compactness, and centroid.
3. **Independent Segmentation** is a 3.22M-parameter LR-ASPP/MobileNetV3 model. Its encoder starts from ImageNet-1K weights (not Kvasir weights); its segmentation head and final four backbone blocks are domain-adapted only on the Kvasir training split. It sees the original image only at inference. Predictions are precomputed for stable demo use.
4. **Disagreement Analyzer** calculates candidate/independent Dice, IoU, boundary F1, centroid shift, area difference, image-edge alignment, and uncertainty.
5. **Decision Agent** is class-weighted logistic calibration with stored coefficients and threshold. Two calibration-derived hard guards prevent auto-accept when boundary compactness is outside the safe envelope or when combined area and disagreement signals indicate a possible missing component. It returns exactly one action and a plain-language explanation.
6. **Correction Tool** creates a conservative candidate-aware fusion and requires an explicit calibration-derived benefit rule, ≥80% held-out correction success, and positive held-out mean Dice gain. The current gate passed and released five proposals for mandatory review. The original candidate remains immutable.
7. **QA Release Gate** requires at least 95% held-out bad-mask recall before a precision/coverage experiment can be promoted. The current frozen candidate achieved 100% synthetic-failure recall and passed this prototype gate.
8. **Audit Logger** records tool trace, model/policy versions, thresholds, latency, model/API calls, tokens, cost, and reviewer events.

## Splits and benchmark

The deterministic seed produces 650 train, 175 calibration, and 175 test images. About 15% of calibration and test candidates are synthetically corrupted across seven rotating categories. Thresholds are frozen before the test pass. The test reference is attached only by `medmask.evaluate` after `analyze_case` returns.

The seven technical probes remain available in the trace, but the reviewer-facing product maps them to two stakeholder-confirmed families:

- **pathology coverage failure:** missing mask, under-segmentation, or missing component;
- **incorrect boundary:** over-segmentation, shift, false additional region, or damaged boundary.

The public demo selector guarantees one coverage failure routed to review, one incorrect-boundary correction proposal when the frozen cache supports it, and one low-risk auto-accept case.

## Web application

The frontend is dependency-free HTML/CSS/JavaScript served locally with Python’s standard library. It loads `frontend/runtime/demo.json` when available and otherwise uses a clearly labeled tiny synthetic fallback. Browser local storage holds illustrative review and adjudication events.

Review records are append-only. Flagging creates a linked adjudication task instead of editing the review. Resolution adds a separate outcome record, and reviewer correctness insights use resolved outcomes only.

The **Business impact** route keeps evidence classes separate. Frozen held-out metrics report the 52.0% reduction in mandatory case inspection. Seeded/local workflow counters are explicitly labelled as a pilot simulation. `frontend/business.js` and `medmask.business` implement the same transparent scenario arithmetic; time and cost remain unknown until the user supplies assumptions. The “10x less” aspiration remains an open operational-definition question.

## Local production foundation

`medmask.production_store` provides an optional SQLite WAL control plane with PBKDF2-SHA256 credentials, hashed expiring sessions, reviewer/senior/admin roles, optimistic revision checks, recursive PHI-key rejection, and an append-only per-case SHA-256 audit chain. `scripts/serve_demo.py` exposes bounded local JSON endpoints and security headers. This is a tested integration seam, not a clinical production claim; see `docs/PRODUCTION_FOUNDATION.md`.

## Governed feedback-to-learning flow

```text
review event + optional structured feedback
  -> FEEDBACK_SUBMITTED (quarantined; active release unchanged)
  -> senior/admin FEEDBACK_ADJUDICATED
  -> LEARNING_CANDIDATE_CREATED | LEARNING_CANDIDATE_REJECTED
  -> offline evaluation (future work)
  -> existing QA recall and correction-quality release gates
  -> admin-only MODEL_OR_POLICY_PROMOTED
```

Every verified learning candidate retains the originating feedback/review ids plus model, policy, candidate-mask, and resulting-mask versions. The active release is a separate singleton state and cannot be changed by feedback submission or adjudication. The browser demonstrates this flow with clearly labelled seeded versus newly recorded local data; the production store and API enforce the durable role and integrity contracts.

The safety view maps ten hazards to controls and evidence classes. Its source of truth is `docs/SAFETY_CASE.md`; it makes no regulatory classification or compliance claim.

## Replaceable production seams

- Replace the prototype LR-ASPP checkpoint with an institution-approved, externally validated segmentation service while retaining the inference interface.
- Connect browser review actions to the authenticated control-plane API and an approved object store for versioned masks.
- Add enterprise identity, authorization, assignment queues, and signed audit records.
- Run within an approved private environment; do not move PHI to this prototype.
