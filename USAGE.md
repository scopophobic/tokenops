# TokenOps Usage Guide

This document explains how the current TokenOps MVP works, how to run it, what it tracks, and what it does not track yet.

## What TokenOps Does Today

TokenOps is a local-first tracking tool. It does not connect to your AI account, browser, editor, or API provider. Instead, it reads local coding-agent log files and compares them with structural code changes in a project.

Current tracking model:

1. You initialize TokenOps for one project.
2. TokenOps stores a baseline snapshot of that project.
3. TokenOps reads local JSONL logs from configured log directories.
4. TokenOps filters out logs from other projects when a session `cwd` clearly points elsewhere.
5. TokenOps extracts prompts, token counts, timestamps, session ids, referenced files, and model names when available.
6. TokenOps extracts local intent metadata: action, target, scope, task type, and confidence.
7. TokenOps compares the latest code snapshot against the previous snapshot.
8. TokenOps calculates an efficiency score from tokens, code structure changes, and churn.
9. TokenOps groups scored sessions by model to compare which models are most efficient for your workflow.
10. TokenOps shows the result in a local dashboard.

No raw prompts, code, or logs are sent anywhere by default. If you configure a Gemini API key, TokenOps sends only redacted aggregate dashboard context for optional suggestions.

## Install

From this repo:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

This installs the `tokenops` CLI.

## Initialize A Project

Run this inside the project you want to track:

```bash
tokenops init .
```

Or pass an explicit path:

```bash
tokenops init /path/to/project
```

This creates:

```text
~/.tokenops/config.toml
~/.tokenops/tokenops.sqlite3
```

During init, TokenOps takes a baseline AST snapshot of the project. Existing code is not counted as newly shipped work.

## Configure Log Paths

By default, TokenOps currently looks for coding-agent logs under:

```text
~/.claude/projects
~/.codex/sessions
~/.local/share/opencode/opencode.db
~/.local/state/opencode/prompt-history.jsonl
```

You can pass a custom log path during init:

```bash
tokenops init . --log-path /path/to/logs
```

For test fixtures in this repo:

```bash
tokenops init . --log-path tests/fixtures
```

## Ingest Logs

Run:

```bash
tokenops ingest
```

This scans the configured log paths for `.jsonl` files and stores new session events in SQLite.
When logs include a `cwd`, TokenOps keeps events inside the initialized project and skips events from unrelated projects.
By default, events without a project signal are kept. To skip unknown-project records from global histories, run:

```bash
tokenops ingest --strict-project
```

It currently understands Claude Code-style JSONL, Codex session JSONL, OpenCode SQLite/prompt-history data, and simple generic records like:

```json
{
  "sessionId": "s1",
  "timestamp": "2026-07-02T10:00:00Z",
  "prompt": "Add a hello function in app.py",
  "usage": {
    "input_tokens": 100,
    "output_tokens": 50
  },
  "referencedFiles": ["app.py"]
}
```

If logs do not include token counts, TokenOps estimates tokens locally.

## Score Sessions

Run:

```bash
tokenops score
```

This scores all unscored sessions. Each score records the before/after code graph snapshot ids used for the weighted delta, so dashboard/API consumers can explain which graph comparison produced the efficiency result. If no baseline snapshot exists, `score` stores an automatic baseline first.

Before starting focused work, you can store a snapshot explicitly:

```bash
tokenops snapshot --reason feature-start
```

Then run your coding agent, ingest logs, and score:

```bash
tokenops ingest
tokenops score
```

If you change scoring or parsing logic and want to refresh derived data while keeping imported sessions, run:

```bash
tokenops resync
```

The current score uses:

```text
raw_efficiency = weighted_delta / max(total_tokens, 1)
score = normalize_0_to_100(raw_efficiency * (1 / (1 + semantic_churn)))
```

Weighted node types:

```python
{
    "function": 1,
    "class": 3,
    "module": 2,
    "api_endpoint": 2,
    "interface": 2,
}
```

Semantic churn is a v1 heuristic. It increases when consecutive prompts appear to touch the same file or scope.

When multiple unscored sessions exist, TokenOps assigns newly added or modified code nodes to the session that most closely matches the changed file or symbol. If there is no file or prompt signal, unmatched delta falls back to the latest unscored session. The score row also stores `before_snapshot_id`, `after_snapshot_id`, and `new_node_count` for the scoring window. The dashboard's Scoring Window panel compares the latest stored snapshot with current files and explains recent zero-score rows.

Model efficiency is calculated from scored sessions grouped by provider and model. The dashboard and `/api/models` show average score, total tokens, shipped node weight, sessions scored, churn, tokens per shipped node, and a confidence label based on how much scored shipped-work data exists.

The dashboard also includes a redacted recent-score table. It shows provider, model, score, tokens, changed-node points, and a short explanation without exposing raw prompts or source code.

## See Terminal Summary

Run:

```bash
tokenops summary
```

Example output:

```text
Efficiency Score: 72
Average Score: 48.5
Tokens Used: 12400
Avg Churn: 1.3
Nodes Shipped: 18
Scored Sessions: 9
```

## Run Continuous Tracking

Run:

```bash
tokenops watch
```

This loops over:

```text
ingest -> score -> sleep
```

Default interval is 5 seconds.

Custom interval:

```bash
tokenops watch --interval 10
```

## Open Dashboard

Run:

```bash
tokenops dashboard
```

Then open:

```text
http://127.0.0.1:3000/dashboard
```

The dashboard currently shows:

- current efficiency score
- total tokens
- average churn
- nodes shipped
- scored sessions
- efficiency over time
- activity by day
- model efficiency comparison
- recent changed-node scores
- intent mix
- latest code graph breakdown
- scoring-window diagnostics
- Cognee graph backend status
- prompting suggestions
- badges
- static profile export control

## Optional Cognee AST Backend

TokenOps works without Cognee by using its built-in Python AST scanner.

To try Cognee:

```bash
pip install -e ".[cognee]"
export TOKENOPS_AST_BACKEND=auto
```

Backend modes:

- `auto`: use Cognee when available, otherwise use Python AST fallback
- `python`: use the built-in Python AST scanner (default)
- `cognee`: require Cognee output; useful for testing integration behavior

With Cognee 1.2.x, TokenOps uses Cognee's code graph entity schema locally. Cognee's LLM-backed extraction path is not enabled by default.

Check availability with:

```bash
tokenops cognee
```

`tokenops doctor` also reports the AST backend.

Cognee Cloud is optional and separate from local graph extraction. Configure it when you want to publish/sync Cognee datasets remotely:

```bash
export COGNEE_SERVICE_URL=https://your-cognee-cloud-instance
export COGNEE_API_KEY=ck_...
tokenops cognee
tokenops cognee-push --dataset main_dataset --mode preserve
```

`tokenops cognee` reports whether cloud publishing is configured without printing secrets.

## Optional Gemini Suggestions

TokenOps can use Gemini for sharper dashboard suggestions.

```bash
export GEMINI_API_KEY="your-key-here"
```

Optional model override:

```bash
export TOKENOPS_GEMINI_MODEL="gemini-3.5-flash"
```

By default, TokenOps uses `gemini-3.5-flash` because this feature needs cheap, fast suggestions. If the key is missing or the request fails, TokenOps falls back to local rule-based suggestions.

You can export these variables in your shell or place them in a local `.env` file:

```text
GEMINI_API_KEY=your-key-here
TOKENOPS_GEMINI_MODEL=gemini-3.5-flash
```

The repo ignores `.env` so local keys do not get committed.

The Gemini payload excludes:

- raw prompts
- source code
- full file paths

It includes:

- summary metrics
- score history
- token counts
- referenced file counts
- referenced file extensions

## Export Public-Safe Profile

Optional GitHub identity can be stored locally:

```bash
tokenops login github --client-id your-github-oauth-client-id
tokenops login github
```

The client id is saved in `~/.tokenops/auth.json` and is not a secret. You can also put `GITHUB_CLIENT_ID=...` or `TOKENOPS_GITHUB_CLIENT_ID=...` in `.env`. After setup, `tokenops login github` opens the browser, shows the GitHub device code, and stores only public identity metadata after approval.

Local testing options:

```bash
tokenops login github --username yourname
tokenops login github --token "$GITHUB_TOKEN"
```

The token path is only a one-time verification shortcut and is not written into `profile.json`. Check or clear identity with:

```bash
tokenops whoami
tokenops logout
```

Run:

```bash
tokenops export-profile --username yourname
```

This creates:

```text
tokenops-profile/profile.json
tokenops-profile/index.html
```

When the dashboard is running, TokenOps also serves a local platform-style profile:

```bash
tokenops profile
```

This prints:

```text
http://127.0.0.1:3000/u/<username>
```

The export includes only metadata:

- username
- score
- average score
- total tokens
- average churn
- nodes shipped
- scored sessions
- badges
- trend
- public GitHub identity metadata when connected
- public graph backend metadata, including Cognee availability

It does not export:

- raw prompts
- source code
- private file paths
- full logs
- repository contents
- GitHub tokens

## Current Codex Support

You are using Codex right now, and TokenOps now has a Codex-specific parser for session logs.

Implemented:

- default discovery under `~/.codex/sessions`
- `session_meta` and `turn_context` project `cwd`
- `event_msg.user_message` prompt text
- `event_msg.token_count` token usage
- referenced files from Codex command calls, patch calls, and patch-apply events
- history-like JSONL records with `session_id`, `ts`, and `text`

Useful checks:

```bash
tokenops providers
tokenops doctor
```

Remaining limitation: Codex formats can change across versions, so referenced-file extraction should keep gaining fixtures from real sessions. Project matching is strongest for session logs because they include `cwd`; prompt-history logs without `cwd` should stay opt-in.

## Current OpenCode Support

TokenOps can read OpenCode local data from:

```text
~/.local/share/opencode/opencode.db
~/.local/state/opencode/prompt-history.jsonl
```

Implemented:

- session directory/project matching from OpenCode `session.directory`
- token totals from `tokens_input`, `tokens_output`, reasoning, and cache token fields
- user prompt text from OpenCode message/part rows when available
- referenced files from OpenCode patch, file, and file-oriented tool parts
- prompt-history fallback records
- provider health through `tokenops providers` and `tokenops doctor`

Remaining limitation: OpenCode token totals and referenced files are session-level signals, so TokenOps attaches the full token total only once per session and applies the session's referenced files to prompt rows from that session. Turn-level attribution can improve if newer OpenCode schemas expose per-turn usage and file references.

## Will It Track Old Projects?

Possibly, if you point TokenOps at a global log directory containing old logs.

Current behavior:

- TokenOps scans the configured log paths.
- It inserts parseable JSONL session events that match the initialized project.
- It skips events whose `cwd` clearly points to another project.
- It keeps events without a project signal by default because they cannot be safely classified.
- `tokenops ingest --strict-project` skips unknown-project events too.

Intended behavior:

- TokenOps should only ingest logs that match the initialized project.
- Matching should use `cwd`, project path, or provider-specific encoded path.
- Old unrelated project logs should be ignored.

This is partially implemented. Explicit strict filtering is available, but provider-specific Codex and Claude encoded-path matching still needs real-world fixtures.

## Does TokenOps Need Account Access?

No, not for local tracking.

Current MVP does not require:

- GitHub login
- Gmail login
- Claude login
- Codex login
- API keys, unless you want optional Gemini dashboard suggestions

Future account support should be optional. Local tracking should keep working without login.

API-key setup and other required user actions are tracked in `USER_ACTIONS.md`.

## Recommended Manual Test

Use the fixture logs:

```bash
tokenops init . --log-path tests/fixtures
tokenops ingest
tokenops score
tokenops summary
tokenops dashboard
```

Then open:

```text
http://127.0.0.1:3000/dashboard
```

For real usage, initialize TokenOps in a small Python project, point it at a known log folder, make a code change through an AI coding tool, then run:

```bash
tokenops ingest
tokenops score
tokenops summary
```

## Current Data Location

Config:

```text
~/.tokenops/config.toml
```

Database:

```text
~/.tokenops/tokenops.sqlite3
```

Generated profile export:

```text
./tokenops-profile/
```
