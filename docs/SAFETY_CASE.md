# MedMask Sentinel — lightweight medical-AI safety case

## Scope and status

This is a traceable safety argument for a local **research annotation QA prototype**. It is not a conformity assessment, CE marking claim, medical-device determination, regulatory classification, or legal advice. Qualification depends on the final intended purpose and must be assessed by qualified regulatory specialists.

Evidence baseline: frozen Kvasir-SEG seed `20260901`; 175 held-out cases; 26 controlled corruptions; 100% bad-mask recall; 52.00% auto-accept coverage; 30.95% alert precision; five mandatory-review corrections at 80% success and `+0.2074` mean Dice gain. Feedback does not alter these values or the active release.

## Hazard-to-control-to-evidence record

### H01 — A bad mask is silently auto-accepted

- **Cause / potential harm:** a candidate appears plausible, independent evidence is weak, or the threshold is too permissive; downstream research data may contain an incorrect region.
- **Initial risk:** high.
- **Preventive controls:** independent image-only second opinion, calibrated policy, hard safety guards, exactly one fail-closed action, research-only intended use.
- **Detective controls / evidence:** ≥95% bad-mask-recall release gate; frozen result 26/26 detected with zero incorrect auto-accepts; QA policy and leakage tests.
- **Residual risk:** the sample is small and synthetic; unseen real failures may differ.
- **Status / owner:** prototype control implemented; ML/safety owner must validate externally before a pilot.

### H02 — A good mask is unnecessarily routed

- **Cause / potential harm:** conservative thresholds or second-opinion errors create false alerts, workload, and alert fatigue.
- **Initial risk:** medium.
- **Controls:** calibrated risk threshold, risk–coverage reporting, alert-precision measurement, no claim that review volume is eliminated.
- **Evidence:** 52.00% held-out auto-accept coverage and 30.95% alert precision are displayed together.
- **Residual risk:** precision remains low and workload may vary by site.
- **Status / owner:** measured; product/clinical workflow owner must set acceptable pilot workload.

### H03 — A proposed correction makes the mask worse

- **Cause / potential harm:** candidate-aware fusion follows a flawed independent mask.
- **Initial risk:** high.
- **Controls:** correction-quality release gate, original mask immutability, mandatory expert review, no silent overwrite.
- **Evidence:** correction tests; frozen gate passed at 80% success and positive mean gain `+0.2074` across five proposals.
- **Residual risk:** one held-out proposal worsened and the sample is very small.
- **Status / owner:** gated research behavior; ML/safety owner must expand external correction evidence.

### H04 — Reference-mask leakage inflates evaluation

- **Cause / potential harm:** ground truth crosses the inference boundary and creates misleading performance.
- **Initial risk:** high.
- **Controls:** `analyze_case` has no reference parameter; data are split before training; reference is attached only after inference.
- **Evidence:** automated inference-signature leakage test and explicit evaluation-only UI panel.
- **Residual risk:** future integrations could accidentally bypass the boundary.
- **Status / owner:** implemented and tested; code owner must preserve the contract in review.

### H05 — The interface creates automation bias

- **Cause / potential harm:** a confident score or correction appears authoritative and discourages independent judgment.
- **Initial risk:** medium-high.
- **Controls:** persistent research-only banner, visible uncertainty/evidence, reference hidden by default, reviewer authority, correction review requirement, no diagnosis language.
- **Evidence:** tested product-surface strings and interactive review/adjudication flow.
- **Residual risk:** usability with real reviewers has not been formally studied.
- **Status / owner:** implemented; human-factors owner must validate comprehension and override behavior.

### H06 — Unverified feedback poisons future learning

- **Cause / potential harm:** one mistaken comment immediately changes weights, thresholds, routing, or masks.
- **Initial risk:** high.
- **Controls:** feedback quarantine, senior/admin adjudication, immutable provenance, offline evaluation status, existing QA/correction gates, admin-only promotion.
- **Evidence:** automated tests show ordinary reviewers cannot adjudicate, active release is unchanged by feedback, and promotion fails unless gates pass.
- **Residual risk:** dataset-curation bias and adjudicator disagreement remain possible.
- **Status / owner:** implemented locally; ML governance owner must define offline dataset and adjudication sampling.

### H07 — PHI is entered into notes, logs, or telemetry

- **Cause / potential harm:** free text or payload fields contain patient identifiers, causing privacy exposure.
- **Initial risk:** high.
- **Controls:** explicit “do not enter patient-identifying information” copy, 500-character note/rationale limits, recursive PHI-like key rejection, local cached path, no external API dependency.
- **Evidence:** nested PHI-field rejection tests and API payload limits.
- **Residual risk:** free-text semantic PHI detection is not implemented; users can still type identifiers in prose.
- **Status / owner:** partial control; privacy/security owner must add approved DLP, retention, and training before real data.

### H08 — Review history is modified or unverifiable

- **Cause / potential harm:** events are overwritten, reordered, or written concurrently, breaking accountability.
- **Initial risk:** high.
- **Controls:** append-only events, optimistic case revision, SQLite transaction, per-case SHA-256 hash chain, role-bound identity and expiring sessions.
- **Evidence:** concurrency, append-only, role, session, and chain-integrity tests.
- **Residual risk:** local SQLite is not a managed, signed, replicated audit service.
- **Status / owner:** local foundation implemented; platform/security owner must design managed storage and backup controls.

### H09 — Drift invalidates the operating threshold

- **Cause / potential harm:** a new dataset, site, device, acquisition protocol, or model version shifts evidence distributions.
- **Initial risk:** high.
- **Controls:** explicit single-dataset limitation, versioned model/policy links, frozen thresholds, local offline demo.
- **Evidence:** documentation only; no external drift monitor is implemented.
- **Residual risk:** high outside Kvasir-SEG.
- **Status / owner:** open; ML monitoring owner must define site/device strata, drift signals, alerting, and stop criteria.

### H10 — An unsupported version is used after an update

- **Cause / potential harm:** feedback or deployment changes produce an untraceable model/policy combination.
- **Initial risk:** high.
- **Controls:** model/policy/mask versions in every feedback candidate, singleton active-release state, verified-candidate requirement, release-gate assertion, admin-only promotion event.
- **Evidence:** provenance and promotion-gate tests; active versions visible in the learning UI.
- **Residual risk:** package signing, rollback, and deployment orchestration are not implemented.
- **Status / owner:** local control implemented; release owner must add signed artifacts and rollback before deployment.

## Evidence classes

- **Passing tests:** executable local contracts for roles, provenance, PHI-like fields, append-only behavior, leakage, release gates, and promotion gating.
- **Measured:** frozen held-out seed `20260901`; values are unchanged by this iteration.
- **Implemented:** observable UI/API behavior without a clinical effectiveness claim.
- **Documentation only / roadmap:** drift, external validation, enterprise identity, DLP, managed audit storage, cybersecurity assessment, quality system, and regulatory qualification.

## Authoritative context

Accessed 2026-08-26:

- MDCG 2019-11 rev.1, *Guidance on Qualification and Classification of Software under MDR/IVDR*: https://health.ec.europa.eu/document/download/b45335c5-1679-4c71-a91c-fc7a4d37f12b_en?filename=mdcg_2019_11_en.pdf
- MDCG 2025-6, *Interplay between MDR/IVDR and the AI Act*: https://health.ec.europa.eu/document/download/b78a17d7-e3cd-4943-851d-e02a2f22bbb4_en?filename=mdcg_2025-6_en.pdf
- European Commission AI Act overview: https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai
- European Commission GDPR processing principles: https://commission.europa.eu/law/law-topic/data-protection/rules-business-and-organisations/principles-gdpr/overview-principles/what-data-can-we-process-and-under-which-conditions_en

The MDCG guidance is non-binding, and product qualification/classification turns on intended purpose and the final product context. These sources inform the hazard framing; they do not certify the prototype.
