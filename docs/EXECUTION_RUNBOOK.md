# Execution runbook

## Main build run

- Model: `gpt-5.6-sol`
- Reasoning effort: `high`
- Prompt: private implementation brief, intentionally excluded from the public repository
- Workspace: this local repository
- Remote actions: limited to the repository owner's explicitly authorized public GitHub handoff

Use one continuous task for the initial vertical slice so the agent retains repository context and telemetry continuity.

## Escalation

Use `xhigh` only for a difficult architecture decision, persistent bug, ground-truth leakage audit, or final quality review when `high` does not produce a reliable result. Use `medium` for later bounded mechanical tasks after the architecture and interfaces are stable.

Before any future GitHub push, follow `docs/GITHUB_HANDOFF.md`.
