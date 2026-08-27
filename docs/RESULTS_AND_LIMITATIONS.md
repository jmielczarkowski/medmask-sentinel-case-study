# Results, assumptions, and limitations

## Frozen held-out result

The final frozen release candidate used seed `20260901`. Of 1,000 Kvasir-SEG pairs, 650 were used for training, 175 for calibration, and 175 for final test evaluation. The test benchmark contained 26 corrupted and 149 unchanged candidates. Model epoch, segmentation threshold, safety thresholds, correction rule, and release contracts were frozen before the test was loaded.

PROMPT-006 did not rerun, retune, or replace this evaluation. PROMPT-007 refreshed the deterministic public demo selection with the same seed and existing checkpoint so it contains the three stakeholder-aligned scenarios. All decision-quality values below remained identical. Local latency changed on the refresh, as expected for a machine/run-dependent measurement, and is not treated as a frozen safety or business outcome. Unverified feedback has no route to mutate the active release.

| Metric | Held-out result |
|---|---:|
| Bad-mask recall at release-candidate policy | 100.00% |
| Required recall for promotion | 95.00% |
| Bad masks incorrectly auto-accepted | 0 |
| Alert precision | 30.95% |
| Auto-accept coverage / workload reduction | 52.00% |
| Human inspection rate | 48.00% |
| Average local latency | 8.87 ms/image |
| LR-ASPP mean Dice when executed | 0.6773 |
| Classical / domain-adapted LR-ASPP calibration Dice | 0.4648 / 0.7077 |
| External API requests | 0 |
| Estimated API cost | $0.00/image |

Compared with the original frozen seed-20260829 baseline, the release candidate improves recall from 96.15% to 100%, alert precision from 21.19% to 30.95%, and coverage from 32.57% to 52.00%. Selective strong-evidence guards bypass the low-risk floor only for fragmented boundaries, extreme candidate/independent disagreement, or a large missing-region signature.

## Correction result

The candidate-aware correction gate selected two calibration cases with 100% precision and mean Dice gain `+0.2465`. On held-out test it issued five proposals: four improved against reference masks, for 80% success and mean Dice gain `+0.2074`. This passed the ≥80% success and positive-gain contract. Every proposal remains mandatory-review only and the original mask is immutable.

## Assumptions

- Unchanged reference masks stand in for the approximately 85% “correct” candidate population.
- The seven synthetic corruption families are controlled failure probes, not estimates of natural error frequency or severity.
- Workload saved is auto-accept coverage; every non-auto-accepted case is considered expert inspection.
- Local deterministic computation uses no paid API. CPU/electricity cost is not estimated.
- Latency is measured on this development machine and should not be generalized to other hardware.
- Seeded reviewer profiles and events demonstrate a working data model but are not real employee records.
- “10x less” is stakeholder wording with an unresolved denominator. It is not yet known whether it refers to review volume, time per case, total researcher time, or cost.
- The business-impact calculator is scenario arithmetic. User-entered minutes and hourly cost are assumptions, not measured organization-specific values.

## Limitations

- Zero failures in 26 synthetic corruptions is encouraging but statistically small and does not establish safety for unattended or clinical use.
- The ImageNet-pretrained, Kvasir-domain-adapted LR-ASPP improves the calibration baseline and reaches about 0.677 held-out mean Dice, but is not an externally validated polyp model.
- Calibration is small and synthetic; confidence is not clinically calibrated.
- Kvasir-SEG is one public colonoscopy dataset. There is no site, device, demographic, prospective, or external-dataset validation.
- Alert precision is low, so many correct masks still reach reviewers.
- The local control-plane foundation adds authentication, role checks, concurrency control, and a durable audit chain, but the illustrative UI does not yet authenticate its review actions against it.
- Enterprise identity, encryption-at-rest strategy, managed secrets/backups, tenant isolation, observability, threat modeling, penetration testing, and formal privacy/regulatory validation remain unimplemented.
- Free-text notes warn against PHI and are length-limited, but semantic PHI/DLP detection is not implemented; the enforceable recursive boundary rejects PHI-like payload keys.
- Feedback candidates are not training data and have not been used for offline retraining. The UI demonstrates governance and provenance, not an improvement claim.
- The POC measures mandatory case-inspection volume, not actual researcher handling time, correction effort, throughput, or cost per validated case. Those outcomes require a workflow pilot.

## P1 work

1. Validate the second opinion on external sites, devices, and an untouched institution-owned dataset.
2. Integrate the UI with enterprise identity and the authenticated control-plane API.
3. Add encrypted managed storage, retention, monitoring, threat modeling, and penetration testing.
4. Clarify the “10x less” target and pre-register a silent-pilot protocol measuring review volume, handling time, redraw effort, throughput, cost, and safety stop criteria.
