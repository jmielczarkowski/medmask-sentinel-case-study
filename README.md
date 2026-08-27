# MedMask Sentinel

MedMask Sentinel is a local research prototype for quality-controlling AI-generated medical segmentation masks. Its black-box upstream contract is deliberately small: **original medical image + final binary candidate mask**. It auto-accepts low-risk masks, routes suspicious cases, preserves an auditable explanation, and records immutable reviewer/adjudication events without requiring upstream logits, confidence maps, or model access.

The current iteration also turns optional reviewer feedback into a governed learning path: feedback is quarantined, independently adjudicated, linked to a versioned learning candidate, evaluated offline, and can affect a future release only after the existing gates. There is no automatic online learning.

> **Research prototype — not for clinical use.** It supports research annotation QA; it does not diagnose patients or replace medical judgment. A proposed correction never overwrites the candidate and the research team remains responsible for the final mask.

> **Independent case study.** This repository is not affiliated with or endorsed by any healthcare organization.

## Quick start

### Requirements

- Python 3.11 or newer;
- PowerShell on Windows, or a terminal with `python3` on macOS/Linux;
- no Node.js, model download, training, external API, or internet connection for the basic demo.

### Run the local demo

From a clean checkout on Windows:

```powershell
.\run_demo.ps1
```

Alternatively, on Windows:

```powershell
python scripts\serve_demo.py --port 4173
```

On macOS or Linux:

```bash
python3 scripts/serve_demo.py --port 4173
```

Then open [http://127.0.0.1:4173/](http://127.0.0.1:4173/). Stop the server with `Ctrl+C`.

The development workspace can use a cached held-out Kvasir-SEG evaluation. Generated assets are intentionally absent from a clean public checkout, so the app enters a clearly labelled deterministic synthetic fallback mode instead of failing.

### Install the development environment and run tests

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`. The complete suite currently contains 27 automated tests.

## Technical overview

MedMask Sentinel is a local-first, human-governed QA layer placed after an upstream segmentation system. Its inference contract accepts only an original image and a final binary candidate mask; reference masks are deliberately excluded from the runtime boundary.

- **QA pipeline:** validates inputs, inspects mask geometry, runs an independent image-only segmentation, measures disagreement, and emits exactly one action: auto-accept, propose a reviewable correction, or route to a researcher.
- **Second opinion:** uses LR-ASPP/MobileNetV3 when locally generated weights are available. The public checkout does not contain model weights and remains usable through its deterministic fallback.
- **Decision policy:** combines calibrated risk with explicit fail-closed safety guards. Thresholds and correction behavior are protected by held-out release gates.
- **Human feedback:** reviewer feedback is quarantined, independently adjudicated, linked to model/policy/mask versions, and can influence only a future offline-evaluated release—never the active model online.
- **Audit and access control:** the optional SQLite WAL control plane provides session authentication, reviewer/senior/admin roles, optimistic concurrency, PHI-like-field rejection, and append-only hash-chained events.
- **Web application:** dependency-free HTML, CSS, and JavaScript served by Python's standard library. Demo interactions stay browser-local unless connected to an authenticated control-plane workflow.
- **Data boundary:** datasets, generated masks, model weights, runtime telemetry, and local databases are excluded from Git. The repository contains code, aggregate evidence, tests, and documentation only.

This is a research annotation QA prototype, not a diagnostic system or a clinically validated medical device.

## Reproduce the benchmark

Kvasir-SEG is not committed. Its terms restrict use to research and education and require citation. Review [the attribution and terms](docs/DATASET_ATTRIBUTION.md) before downloading.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m medmask.cli download
python -m medmask.cli evaluate
```

The baseline evaluation command:

1. creates a seeded 650/175/175 train/calibration/test split;
2. trains a lightweight color/spatial second-opinion model on training images and references;
3. tunes its segmentation threshold and the explicit risk policy on calibration only;
4. creates a controlled 15% synthetic failure benchmark on the untouched test split;
5. runs the QA boundary without access to reference masks;
6. calculates held-out results afterward; and
7. writes ignored runtime telemetry to `telemetry/runtime/` and ignored demo assets to `frontend/runtime/`.

Use a custom extracted dataset location with:

```powershell
python -m medmask.cli evaluate --dataset-root C:\path\to\Kvasir-SEG
```

## Measured held-out result

Final frozen release candidate: seed `20260901`, 175 test cases, 26 synthetically corrupted candidates. It passed both the QA recall gate and the correction-quality gate.

| Measure | Result |
|---|---:|
| Release-candidate bad-mask recall | 100% (26/26) |
| Auto-accept coverage | 52.0% (91/175) |
| Bad masks incorrectly auto-accepted | 0 |
| Alert precision | 31.0% |
| Mean local latency | 8.9 ms/case |
| LR-ASPP mean Dice when executed | 0.6773 |
| Released correction proposals | 5 (review required) |
| External API calls and estimated API cost | 0 / $0.00 |

The ImageNet-pretrained LR-ASPP/MobileNetV3 model was domain-adapted only on the 650-case training split by fine-tuning its segmentation head and final four backbone blocks. On calibration it improved mean Dice from `0.4648` for the classical baseline to `0.7077`; its frozen held-out mean Dice was `0.6773`.

Selective strong-evidence guards retained zero misses while improving coverage. The correction gate released five proposals: 80% improved against the held-out references, with mean Dice gain `+0.2074`. They remain explicitly reviewable and never silently replace the candidate.

### Reproduce the final ML run

After the base installation and dataset download above, install the CPU ML runtime and run:

```powershell
python -m pip install torch==2.13.0 torchvision==0.28.0 --index-url https://download.pytorch.org/whl/cpu
python -m scripts.train_second_opinion --seed 20260901 --image-size 128 --epochs 8
python -m scripts.correction_gate_diagnostics models/lraspp_seed20260901.pt --seed 20260901 --image-size 128
python -m medmask.cli evaluate --seed 20260901 --image-size 128 --second-opinion-model models/lraspp_seed20260901.pt
```

Model weights remain ignored by Git. The ordinary cached demo still requires no PyTorch installation or live training.

These measurements are generated from the held-out test report, not invented UI constants. See [results and limitations](docs/RESULTS_AND_LIMITATIONS.md).

Later product iterations intentionally preserved this frozen result while adding feedback governance, safety evidence, stakeholder-aligned failure families, and business-impact scenarios. The upstream system supplies only an image and binary mask, and researchers perform the final correction for research use. A deterministic cache refresh can produce different local latency because latency is machine/run dependent; it does not alter the frozen decisions or quality metrics.

## Business impact and the unresolved 10x target

The controlled benchmark reduces mandatory case-by-case inspection from 175 cases to 84: 91 inspections are avoided, a **52.0% reduction in mandatory inspection volume**. This is not evidence that researcher time or cost fell by 52%.

The new **Business impact** view deliberately separates:

- frozen model-safety evidence;
- locally changing, clearly seeded pilot-operation counters; and
- configurable time/cost scenario estimates.

The calculator does not contain invented organization-specific review time or labor cost. A user supplies cases, baseline minutes per inspection, and loaded hourly cost; every result is labelled as a scenario to validate in a workflow pilot.

Stakeholder feedback described the desired outcome as “10x less”. Until clarified, this remains an aspiration rather than an acceptance criterion: it could mean reviewing approximately 10% of images or spending ten times less time per case.

## Test and validate

```powershell
python -m unittest discover -s tests -v
python -m compileall -q medmask scripts
node --check frontend/app.js
```

The Node command is only a JavaScript syntax check; it is not required to run the demo.

## Repository map

- `medmask/` — benchmark, mask operations, second opinion, policy, and evaluation.
- `frontend/` — dependency-free responsive web application.
- `tests/` — critical logic, leakage-boundary, and artifact tests.
- `telemetry/` — development telemetry plus ignored per-case runtime telemetry.
- `docs/` — architecture, results, demo, dataset, deployment, and handoff notes.

## Public repository boundary

This public repository intentionally excludes raw recruitment prompts, downloaded Kvasir-SEG data, generated medical images and masks, model weights, runtime databases, per-case telemetry, and the private presentation binary. The presentation outline remains available as documentation, but the deck itself is not redistributed because it contains source-dataset-derived visual material.

The source code is available under the [MIT License](LICENSE). Kvasir-SEG and other third-party materials are not covered by that license; their original terms and required citation remain authoritative.

## Key documents

- [Architecture and data flow](docs/ARCHITECTURE.md)
- [Results, assumptions, and limitations](docs/RESULTS_AND_LIMITATIONS.md)
- [Dataset attribution and terms](docs/DATASET_ATTRIBUTION.md)
- [Friday demo script](docs/DEMO_SCRIPT.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Production foundation](docs/PRODUCTION_FOUNDATION.md)
- [Lightweight safety case](docs/SAFETY_CASE.md)
- [Tester-feedback register](docs/TESTER_FEEDBACK_REGISTER.md)
- [Design context and boundaries](docs/DESIGN_CONTEXT.md)
- [Stakeholder clarification questions](docs/STAKEHOLDER_QUESTIONS.md)
- [Presentation outline](docs/PRESENTATION_OUTLINE.md)
