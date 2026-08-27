# Presentation-ready build summary

## Headline totals

| Measure | Honest total |
|---|---:|
| Calendar time from structured brief through final delivery | 21h 46m 51s (includes explicit user-requested pauses) |
| Measured agent elapsed time | 3h 29m 38s, excluding DEV-012 whose active duration was unavailable |
| Active human time | Not available; not measured by the platform |
| Recorded agent runs | 16 (one predates structured timing; one spans an overnight pause) |
| Token usage | Unavailable; the platform did not expose task token totals |
| Safe repository files after implementation | 61 |
| Automated tests | 27 passing |

Measured agent time sums DEV-001 through DEV-011 and DEV-013 through DEV-015. DEV-000 predates structured timing, and DEV-012 has no duration because it contains a user-requested overnight pause and the platform did not expose active elapsed time. DEV-014 begins with the first material file write and DEV-015 with the first post-pause validator timestamp, so both are explicitly lower bounds. Calendar time runs from the first structured telemetry timestamp (`2026-08-26T17:41:46+02:00`) through final revalidation (`2026-08-27T15:28:37+02:00`) and includes user-requested pauses. It is not active human time.

## Timeline

`Problem framing → telemetry and repository safety → benchmark → QA engine → review web app → safety calibration → LR-ASPP second opinion → correction gate → precision experiment → miss recovery → domain adaptation → production foundation → governed feedback → safety case → stakeholder alignment → business-impact scenarios → final deck and validation`

## Division of work

The human owned the product brief, safety boundary, tester feedback, stakeholder outreach, pause/resume decision, and permission to continue. Codex translated the prompts and stakeholder answers into the benchmark, explicit QA workflow, evaluation, local web experience, governed reviewer-feedback model, hazard-to-control evidence record, business-impact scenarios, automated tests, documentation, and presentation. This summary covers implementation before the separately authorized public GitHub handoff.

## Rework disclosed

1. The Python dataset downloader encountered a host CA-bundle error; an OS-native `curl` fallback was added and verified.
2. The Sites scaffold could not run because the pinned native dependency build scripts were blocked by the workspace supply-chain policy. The policy was preserved, and the UI was delivered as a dependency-free static local app.
3. One multi-operation patch was split into safe smaller patches after a verification rejection.
4. An initial logistic correction-benefit gate could not meet the calibration precision target, so it was replaced with a small inspectable two-condition rule selected on calibration only.
5. That frozen rule failed on held-out test (50% success and negative mean Dice gain); a fail-closed release circuit breaker was therefore activated and no correction proposals were shipped.
6. Training the risk model on the larger train split increased recall on the development seed but produced substantially more false alerts, so that change was reverted before the new held-out test.
7. The final frozen precision experiment improved alert precision and coverage but missed the 95% recall floor; the improved correction gate also stopped at 75% versus its 80% floor. Both were recorded but not promoted.
8. The Windows launcher initially encountered a broken Store Python alias; candidate ordering was corrected to prefer the verified bundled runtime, and HTTP startup was revalidated.
9. The presentation chart initially rendered decimal Dice scores with misleading milli-unit labels; the chart was rebuilt on an explicit ×100 scale and visually rechecked.
10. SQLite context managers committed but did not close their connections on Windows; the connection wrapper now commits/rolls back and always closes, and both production-store tests pass.
11. The deck overflow test initially lacked packaged runtime environment paths; the official bundled Node, module, and binary paths were supplied and the test passed.
12. The bundled template inventory helper expected an unavailable `unzip` executable; equivalent read-only inspection through the required artifact tool completed the inventory without altering the source deck.
13. Local browser navigation was blocked by the browser URL policy; the restriction was preserved and final verification used the complete automated suite, local HTTP checks, rendered deck inspection, and static UI-contract tests.
14. The bundled Python runtime lacked the installed Torch package, so the verified project virtual environment was used for the deterministic cache refresh.
15. The bundled template inventory helper expected an unavailable `unzip` executable; the deck was fully inspected through the required artifact tool and the fallback was recorded.
16. Render inspection exposed two multiline-copy layout defects in the deck; both slides were corrected and individually re-rendered before final validation.
17. A newer fidelity validator classified the separate read-only ZIP/XML audit script as a possible mutation source; the edit-source scope was narrowed to the actual artifact-tool authoring module and the fidelity test passed without changing the deck.

Exact prompt history and the dataset-derived presentation remain in the private workspace. Per-case product telemetry is generated separately in ignored `telemetry/runtime/`.
