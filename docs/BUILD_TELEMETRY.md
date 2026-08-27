# Build telemetry for the recruitment prototype

This project records two separate kinds of telemetry. They must not be mixed in the presentation.

## 1. Development telemetry

This describes how the prototype was built with coding agents.

Record for every meaningful agent run:

- start and end timestamp;
- wall-clock duration;
- agent and model name;
- goal and result;
- private prompt ID or sanitized goal summary;
- files changed and tests executed;
- tool calls when available;
- input, cached, and output tokens when exposed by the provider;
- token source: `api_exact`, `platform_aggregate`, `ui_reported`, `estimated`, or `unavailable`;
- human intervention and rework.

The canonical public log is `telemetry/agent_runs.csv`. Raw prompts remain private; the public log retains only IDs and bounded summaries.

Never fabricate unavailable token data. An unavailable value is more credible than a false exact number.

## 2. Product runtime telemetry

This describes the cost of running MedMask Sentinel, independently from the cost of developing it.

Record per analyzed case:

- end-to-end latency;
- latency per QA tool;
- tools and model versions used;
- number of model/API requests;
- exact input, cached, output, and total tokens when returned by an API;
- estimated monetary cost and the price/version used for calculation;
- final decision: auto-accept, proposed correction, or human review.

Runtime telemetry will be implemented with the product and stored separately from development telemetry.

## Measurement rules

1. Use ISO 8601 timestamps including the timezone.
2. Duration is `end - start`, not a subjective estimate.
3. Preserve exact prompts in the private workspace; publish only IDs or sanitized summaries.
4. Mark every token number with its source.
5. If only an aggregate is available, label it as aggregate and do not attribute it to a single run.
6. Separate active human time, elapsed agent time, and total calendar time.
7. Count a correction or retry as rework instead of hiding it.
8. Record failed experiments because they show the real iteration cost.

## Recommended presentation slide

Title: **From brief to working prototype: AI-assisted delivery**

Show no more than six headline values:

- calendar time from brief to demo;
- active human time;
- agent elapsed time;
- number of agent runs;
- exact or explicitly estimated token usage;
- code/tests/docs produced.

Add a compact timeline:

`Problem framing -> Benchmark -> QA engine -> Web app -> Evaluation -> Demo & deck`

Include one representative initial prompt and one refinement prompt. The conclusion should focus on division of work: the human owned product judgment, safety boundaries, and validation; agents accelerated research, implementation, testing, and documentation.

## Current verified snapshot — 2026-08-27

- 16 recorded agent runs; one predates structured timing and one contains an overnight pause with no active-duration value.
- 3h 29m 38s measured agent elapsed time across runs with usable durations. `DEV-014` and the post-pause `DEV-015` are explicitly lower bounds from the first observable work timestamps.
- 21h 46m 51s calendar time from the first structured timestamp through final post-pause revalidation; it includes user-requested pauses and is not active human time.
- 61 safe repository files and 27 passing automated tests.
- exact token totals remain unavailable and must be presented as unavailable, not estimated.
- the final stakeholder-alignment iteration converted four answers into product, demo, documentation, business-impact, and presentation changes; its raw prompt remains private.
