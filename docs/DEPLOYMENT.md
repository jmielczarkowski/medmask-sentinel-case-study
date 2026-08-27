# Deployment

## Local demo (recommended)

```powershell
.\run_demo.ps1
```

This binds to `127.0.0.1:4173`, serves only static public files, and makes no external API calls.

## Docker

The container deliberately ships only the safe fallback unless a locally generated `frontend/runtime/` directory is copied into a private image build context by an authorized operator.

```powershell
docker build -t medmask-sentinel:local .
docker run --rm -p 4173:4173 medmask-sentinel:local
```

## Production direction

Deploy on-premise or within an approved private environment. Required work includes:

- enterprise authentication and case-level authorization;
- encrypted object storage for immutable mask versions;
- append-only database audit events with retention policy;
- private model serving and version registry;
- PHI controls, logging redaction, backups, monitoring, and incident response;
- validated dataset/model governance, clinical safety review, and applicable quality/regulatory processes.

The source repository may be public, but only public non-PHI material belongs in it. Raw prompts, dataset-derived presentation assets, downloaded data, generated masks, weights, runtime databases, and per-case telemetry remain private. A live or clinical deployment still requires separate explicit authorization and the controls above; follow the [GitHub handoff checklist](GITHUB_HANDOFF.md) before every push.
