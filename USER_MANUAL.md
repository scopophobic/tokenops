# TokenOps User Manual

## What TokenOps Does

TokenOps tracks AI coding usage and workflow quality from local data.

It reads:

- Codex logs from `~/.codex`
- Claude logs from `~/.claude`
- OpenCode logs from `~/.local/share/opencode` and `~/.local/state/opencode`
- local Git state
- local quality command results
- code-structure snapshots from the built-in Python AST backend

It does not upload raw prompts or source code for the core dashboard.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[cognee]"
```

## First Run

```bash
tokenops init .
tokenops doctor
tokenops ingest --strict-project
tokenops quality
tokenops score
tokenops summary
tokenops dashboard
```

Open:

```text
http://127.0.0.1:3000/dashboard
```

## Recommended Workflow

Before a focused AI coding session:

```bash
tokenops snapshot --reason feature-start
```

After the AI coding session:

```bash
tokenops ingest --strict-project
tokenops quality
tokenops score
tokenops summary
```

Then refresh the dashboard.

## Dashboard Sections

### Overview

Shows headline evidence:

- AI Work Evidence: risk-adjusted graph evidence per token
- Validated Estimate: broader quality-weighted estimate
- Evidence Tokens: tokens tied to scored graph output
- Score Coverage: how much observed work has enough evidence

### Usage

Shows token usage by plan window, day, month, model, and project area.

Codex plan status reads local Codex status events. It can show rate-limit percentages and reset times. It cannot show exact subscription token allowance unless the provider exposes that locally.

### Models

Compares models by evidence-backed work, not raw volume.

Use it to ask:

- Which model produced validated output with fewer tokens?
- Which model has enough samples to trust?
- Which model is consuming the most tokens?

### Workflow Quality

This is the main workflow health view.

It tracks:

- Evidence coverage
- Validated work
- Rework control
- Workflow focus
- Reviewability
- Token signal

Low workflow confidence means TokenOps needs better scoring windows, quality checks, or richer logs.

### Optional Cognee Adapter

Cognee is not required for TokenOps. The built-in Python AST scanner is the default code-structure backend. Cognee remains an optional experimental adapter for hackathon compatibility and future memory experiments.

TokenOps uses it to:

- normalize files, functions, classes, interfaces, and endpoints into graph nodes
- compare before and after code graph snapshots
- connect token spend to changed code structure
- prepare future Cognee Cloud graph publishing

Why this matters:

- Raw token usage only says how much AI was used.
- Raw line count only says how much text changed.
- Cognee-style graph intelligence shows what code structure changed.
- TokenOps uses that graph to make AI coding work inspectable and evidence-backed.

The snapshot comparison, attribution, storage, and scoring logic belong to TokenOps and work without Cognee. Do not present Cognee as the product's technical backbone unless a concrete recall or semantic-memory workflow is implemented.

### Graph Evidence

This section explains what the graph contributes:

- current graph node count
- changed evidence count
- weighted graph evidence
- unscored sessions
- node-type breakdown
- recent evidence rows

This replaced the old abstract graph map because the map was not actionable.

### Quality

Shows recorded quality checks and Git signals.

Run:

```bash
tokenops quality
```

Or provide explicit commands:

```bash
tokenops quality --cmd "python3 -m unittest discover -s tests"
```

## Important Accuracy Notes

TokenOps does not prove developer productivity.

It estimates workflow health from evidence:

- token usage
- graph-backed code output
- test and quality signals
- churn and reviewability
- data coverage

More code does not mean better work. Large changes get diminishing returns and broad diffs can reduce confidence.

## Cognee Commands

Check local Cognee status:

```bash
tokenops cognee
```

Use Cognee Cloud publishing when configured:

```bash
export COGNEE_SERVICE_URL=https://your-cognee-cloud-instance
export COGNEE_API_KEY=ck_...
tokenops cognee-push --dataset main_dataset --mode preserve
```

## Account And Profile

Optional GitHub login:

```bash
tokenops login github --client-id <client-id>
tokenops login github
tokenops whoami
```

Export a safe profile:

```bash
tokenops export-profile --username yourname
```

The profile export excludes raw prompts, source code, private tokens, and API keys.

## Troubleshooting

If the dashboard looks stale:

```bash
lsof -nP -iTCP:3000 -sTCP:LISTEN
kill <PID>
tokenops dashboard
```

Then hard refresh the browser.

If scores are zero:

- run `tokenops snapshot` before the next focused session
- run `tokenops ingest --strict-project`
- run `tokenops quality`
- run `tokenops score`
- check `Advanced diagnostics` for zero-score reasons

If confidence is low:

- increase score coverage
- run quality checks
- keep scoring windows tighter
- make smaller reviewable changes
- make sure provider logs include project `cwd` and file references
