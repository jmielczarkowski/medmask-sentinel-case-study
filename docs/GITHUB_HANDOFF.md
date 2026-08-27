# Public GitHub handoff checklist

Public repository: `https://github.com/jmielczarkowski/medmask-sentinel-case-study`.

## Current policy

- Keep source, sanitized documentation, tests, and aggregate development telemetry in Git.
- Keep raw recruitment prompts and the source-dataset-derived presentation binary private.
- Do not commit secrets, credentials, PHI, private medical data, downloaded datasets, generated masks, runtime logs, or model weights.
- Keep Kvasir-SEG outside Git. Provide a reproducible download/preparation script and checksums instead.
- Commit only small synthetic fixtures that are clearly safe and required by automated tests.
- License repository-owned source under MIT; third-party dataset terms remain separate.

## Before the first push

1. Confirm the active GitHub CLI account is `jmielczarkowski`.
2. Re-read the Kvasir-SEG research/educational-use and attribution terms.
3. Review `git status --short` and every staged diff.
4. Verify that no `.env`, credentials, raw prompts, deck binaries, datasets, medical images, runtime logs, databases, or model weights are staged.
5. Search tracked files and Git history for secrets, personal data, and unusually large files.
6. Run the full test suite, syntax checks, and clean-start HTTP smoke test.
7. Ensure README setup works from a clean checkout.
8. Confirm that generated metrics are traceable to the documented frozen evaluation.

Never place a GitHub token directly in the remote URL or committed files. Use the GitHub CLI credential store and a GitHub `noreply` author email.

## Pre-push verification

```powershell
git status --short
git diff --cached --check
git diff --cached
git ls-files
```

If model weights ever need versioning, decide explicitly whether to use Git LFS or an external artifact store. Do not add large binaries to normal Git history first.
