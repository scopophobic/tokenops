# TokenOps Hackathon Demo Runbook

## Product Pitch

TokenOps is a local-first AI coding efficiency and productivity dashboard. It reads coding-agent logs, compares token spend to structural code output, records quality checks, and produces a developer productivity estimate without uploading raw prompts or source code.

## Demo Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[cognee]"
tokenops init .
```

Optional keys in `.env`:

```bash
GEMINI_API_KEY=...
GITHUB_CLIENT_ID=...
```

## Demo Flow

1. Detect local coding agents:

```bash
tokenops doctor
```

2. Ingest project-matching sessions:

```bash
tokenops ingest --strict-project
```

3. Store a clean graph checkpoint:

```bash
tokenops snapshot --reason demo-start
```

4. Run quality checks:

```bash
tokenops quality
```

5. Score new sessions:

```bash
tokenops score
tokenops summary
```

6. Open the dashboard:

```bash
tokenops dashboard
```

Visit:

```text
http://127.0.0.1:3000
```

7. Export a profile:

```bash
tokenops export-profile --username yourname
open tokenops-profile/index.html
```

## Finish Checklist

Must be done before presentation:

- Run `tokenops doctor` and confirm Codex/Claude/OpenCode provider health.
- Run `tokenops cognee` and confirm the dashboard shows the Cognee Intelligence Layer.
- Run `tokenops ingest --strict-project`, `tokenops quality`, `tokenops score`, and `tokenops summary`.
- Hard refresh the dashboard and verify the full-year token calendar, plan status, Cognee panel, graph map, model choice, and quality sections.
- Export `tokenops-profile/` and check that it contains no raw prompts, source code, private tokens, or API keys.

Can wait until after the demo:

- Hosted account system.
- Deeper Cognee Cloud memory/recall flows.
- Provider billing integrations for exact subscription allowances.
- Multi-language graph extraction beyond the current Python-first path.

## What To Show

- Efficiency Score: latest changed-node coding session.
- Productivity Estimate: output, AI efficiency, task evidence, quality, and data coverage.
- Token Usage: observed tokens vs scored tokens vs ignored incomplete rows.
- Model Efficiency: which model produced the most shipped structure per token.
- Quality Checks: recorded test/lint/typecheck pass/fail evidence.
- Provider Health: Claude, Codex, and OpenCode local log detection.
- Powered by Cognee: code graph extraction, graph snapshot comparison, token-to-code attribution, and optional cloud readiness.

## Cognee Demo Script

Use this wording:

```text
Cognee is the code intelligence layer in TokenOps. We use it to represent the codebase as a graph of files, functions, classes, interfaces, and endpoints. TokenOps snapshots that graph before and after AI coding work, then compares the graph delta with token spend. That is how the score answers: did the AI session create inspectable code evidence, or did it only spend tokens?

This is why Cognee is valuable in the product: without a code graph, TokenOps would only be a token counter. Cognee gives it structured code knowledge, graph comparison, and a path to Cognee Cloud publishing.
```

Point at these dashboard areas:

- Powered by Cognee ribbon: first-viewport proof that Cognee is central to the product.
- Powered by Cognee panel: shows whether Cognee is active, whether Cognee Cloud is configured, and what graph role it is playing.
- Graph Evidence: proof that TokenOps is working with code structure instead of just raw chat logs.
- AI Efficiency and Model Choice: these scores use changed graph nodes as the denominator for token efficiency.

Current implementation:

- Local Cognee package detection is supported.
- TokenOps normalizes Cognee code graph entities into its scoring graph.
- Python AST fallback keeps the demo reliable when Cognee Cloud/API credentials are not configured.
- Cognee Cloud publishing is ready through `tokenops cognee-push` once `COGNEE_SERVICE_URL` and `COGNEE_API_KEY` are set.

## Accuracy Language

Use this wording:

```text
This is not pretending to be a perfect productivity truth. The AI efficiency score is calculated from token spend and detected structural code output. The productivity estimate adds quality checks, task evidence, Git signals, and data coverage. Confidence rises as more sessions have full graph and quality data.
```

## Privacy Language

Use this wording:

```text
TokenOps is local-first. The dashboard reads local logs and source structure. Static profile export excludes raw prompts, source code, and private file paths. Gemini suggestions use redacted aggregate context unless prompt-level intent classification is explicitly enabled.
```

## Deployment Options

### Local Demo

Best for judging:

```bash
tokenops dashboard --host 127.0.0.1 --port 3000
```

### LAN Demo

Useful if judges need to open it from another device on the same network:

```bash
tokenops dashboard --host 0.0.0.0 --port 3000
```

### Static Profile

Public-safe artifact:

```bash
tokenops export-profile --username yourname
```

Deploy `tokenops-profile/` to GitHub Pages, Netlify, or Vercel as static files.

## Next Hosted Product Step

Add `tokenops publish-profile`:

- GitHub login
- metadata-only upload
- public `/u/<username>` page
- no raw prompts
- no source code
