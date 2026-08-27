# Demo script (9–10 minutes)

## 0:00 — Frame the problem

“Stakeholder discovery identified two primary problems: the mask can miss some or all of the pathology, or its boundary can be wrong. The upstream integration provides only the final image and binary mask. MedMask Sentinel is a research annotation QA layer—not a diagnostic system.”

Point to the persistent **Research prototype — not for clinical use** banner.

## 0:45 — Show frozen safety evidence

Open **Batch dashboard**. State both results without blending them:

- “The frozen release candidate recalls all 26 synthetic failures while auto-accepting 52.0% of the batch; alert precision is 31.0%.”
- “The seed-20260901 domain-adapted LR-ASPP reaches 0.677 held-out Dice after improving calibration Dice from 0.465 to 0.708 versus the classical baseline.”
- “The correction gate released five mandatory-review proposals; 80% improved, with mean Dice gain +0.207, without overwriting the originals.”

Call out zero API calls and the controlled synthetic benchmark. Explain that local latency varies by machine and rerun and is not a business outcome.

## 1:35 — Show business impact without overstating it

Open **Business impact**. Separate the two columns explicitly:

- “The frozen benchmark reduces mandatory case inspection from 175 to 84 cases: 91 inspections avoided, or 52.0%.”
- “The pilot-operation counters are seeded simulation, not production evidence. They change as reviews and feedback are recorded.”
- “Time and cost stay blank until assumptions are supplied. The calculator labels every output as a scenario.”

Say: “The stakeholder aspiration is 10x less manual effort. I would clarify whether that means reviewing only 10% of cases or spending ten times less time per case. The POC does not claim that target is achieved.”

## 2:35 — Triage three stakeholder-aligned cases

Open **Review queue**. Point out the stakeholder-facing failure family and the lower-level technical probe.

1. Open a **Pathology coverage failure** routed to human review.
2. Open an **Incorrect boundary** with a proposed correction and point to **Requires researcher approval**.
3. Open the low-risk **Auto accept** case to show what leaves the mandatory queue.

## 3:35 — Explain one decision

On **Case detail**, adjust overlay opacity. Compare the candidate with the cached independent image-only view. Read the risk explanation and walk down the tool trace. Reveal the reference only after emphasizing that it was unavailable at inference.

## 4:35 — Record expert knowledge

Select a reviewer and record Accept, Replace, Escalate, or Second opinion with confidence, reason, and a comment. Show the new immutable audit event and version link.

## 5:20 — Flag and adjudicate

Flag the review as potentially incorrect. Assign a different senior adjudicator. Resolve the task as Uphold or Overturn, with a reason and resulting mask version. Point out that the original event was not erased.

## 6:05 — Show reviewer insights safely

Open **Reviewer insights**. Explain that correctness-related metrics update only from resolved adjudications; AI disagreement alone is not called an error. Position it as calibration, training, and routing—not employee ranking.

## 6:40 — Turn feedback into governed evidence

Review a suspicious case and complete the optional feedback fields. Say: “This feedback is quarantined. The active seed-20260901 model and policy have not changed.” Open **Learning backlog**, distinguish seeded demo records from the newly recorded one, and adjudicate it as a different senior reviewer. Show the linked learning candidate and its `not started` offline-evaluation state.

Use this message: “Human feedback does not immediately retrain the model. It enters an auditable learning pipeline, is independently adjudicated, evaluated offline, and can influence a future version only after the same release gates that protect the current workflow.”

## 7:55 — Show safety evidence

Open **Safety & evidence**. Connect the bad-mask, unsafe-correction, leakage, feedback-poisoning, PHI, audit-integrity, drift, and version hazards to implemented evidence. State clearly that this is not certification or a regulatory classification.

## 8:45 — Close with safety and roadmap

Open **Audit & methodology**. Point to the explicit black-box contract, ground-truth isolation, the live local control-plane status, and limitations. Close with: “The prototype proves the workflow, governed learning, and measurement discipline. The next step is to define the 10x outcome, run a silent workflow pilot, and measure real researcher time without increasing autonomous authority.”

## Backup

If the generated cache is unavailable, the app enters visibly labeled fallback mode. If the browser is unavailable, show `telemetry/runtime/evaluation.json` and the screenshots captured before the meeting. The demo never depends on live training or an external API.
