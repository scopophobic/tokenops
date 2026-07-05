# TokenOps Status And Roadmap

This document explains what has been implemented, what is partially implemented, and what still needs to be built.

## Current Status

TokenOps is now a working local MVP scaffold. It can be installed as a Python package, initialized for a project, ingest local Claude/Codex/OpenCode logs with basic project filtering, score sessions, run a local dashboard, optionally generate Gemini suggestions, optionally use a Cognee AST backend, and export a static profile.

It is not yet the full product described in `plan.md`. The biggest missing pieces are deeper Cognee memory analysis, better time-window session/change attribution, richer dashboard UX, and optional account-backed public profiles.

## Implemented

### Package And CLI

Implemented:

- `pyproject.toml`
- `tokenops` Python package
- console command: `tokenops`
- CLI commands:
  - `tokenops init`
  - `tokenops ingest`
  - `tokenops score`
  - `tokenops snapshot`
  - `tokenops resync` to refresh derived state without dropping sessions
  - `tokenops summary`
  - `tokenops watch`
  - `tokenops dashboard`
  - `tokenops profile`
- `tokenops cognee`
- `tokenops cognee-push`
  - `tokenops login github`
  - `tokenops whoami`
  - `tokenops logout`
- `tokenops export-profile`
- `tokenops providers`
- `tokenops doctor`

Main file:

```text
tokenops/cli.py
```

### Local Config

Implemented:

- config directory under `~/.tokenops`
- config file at `~/.tokenops/config.toml`
- default database path at `~/.tokenops/tokenops.sqlite3`
- default Claude log root at `~/.claude/projects`
- default Codex log root at `~/.codex/sessions`
- default OpenCode DB at `~/.local/share/opencode/opencode.db`
- default OpenCode prompt history at `~/.local/state/opencode/prompt-history.jsonl`
- custom log paths through `--log-path`
- local `.env` loading for optional keys
- strict ingest filtering with `tokenops ingest --strict-project`

Main file:

```text
tokenops/config.py
tokenops/env.py
```

### SQLite Storage

Implemented tables:

- `sessions`
- `nodes`
- `scores`
- `intents`

Stored data:

- session id
- provider
- timestamp
- prompt text
- input tokens
- output tokens
- total tokens
- model names when provider logs expose them
- cwd
- referenced files
- source log file
- source log line
- AST node snapshots
- score components
- intent action, target, scope, task type, and confidence

Main file:

```text
tokenops/db.py
```

### Log Parsing

Implemented:

- JSONL discovery
- generic JSONL parsing
- Claude Code-style normalization
- basic project filtering by session `cwd`
- token count extraction from common usage fields
- local token estimate fallback
- referenced file extraction from common fields

Main file:

```text
tokenops/logs.py
```

Current limitation:

- Codex session JSONL parsing is implemented for `~/.codex/sessions`.
- Codex prompt-history parsing is supported for history-like JSONL files, but default ingest prefers session logs because they carry project cwd.
- Codex referenced-file extraction is implemented for command calls, patch calls, and patch-apply events.
- OpenCode SQLite parsing is implemented for `~/.local/share/opencode/opencode.db`.
- OpenCode prompt-history parsing is implemented for `~/.local/state/opencode/prompt-history.jsonl`.
- OpenCode referenced-file extraction is implemented for patch, file, and file-oriented tool parts.
- Project filtering is still limited by whether provider logs include `cwd`.
- Historical logs without `cwd` may still be ingested if they are in the configured path.

### AST Snapshot And Delta

Implemented:

- Python AST parser
- optional Cognee AST backend adapter
- `TOKENOPS_AST_BACKEND=auto|python|cognee`
- module/function/class detection
- route-like API endpoint detection from decorators
- interface-like class detection from `Protocol` or `ABC`
- weighted node delta calculation
- baseline snapshot during `tokenops init`

Main file:

```text
tokenops/ast_graph.py
```

Current limitation:

- Only Python AST is supported.
- Cognee is optional and not installed by default.
- Cognee 1.2.2 no longer exposes the old `codify()` API; TokenOps uses Cognee's current code graph entity schema when available.
- Modified-node detection is implemented for local Python AST snapshots and Cognee-normalized nodes that can be mapped back to local Python source.

### Scoring

Implemented:

- weighted architectural delta
- total token usage
- semantic churn heuristic
- file/prompt-based code delta assignment to sessions
- added and modified structural node detection
- 0-100 normalized score
- score component persistence
- before/after graph snapshot ids and new node count on each score
- explicit snapshot metadata with timestamp, reason, project path, and node count
- automatic baseline snapshot creation when scoring starts without a snapshot
- model-level efficiency aggregation by provider and model
- model confidence labels based on scored sessions and shipped nodes

Main file:

```text
tokenops/scoring.py
```

Current limitation:

- Delta assignment now matches added and modified code nodes to sessions by referenced file, prompt file mention, or symbol mention.
- If no signal exists, unmatched delta falls back to the latest unscored session.
- Session-to-code-change mapping is now tied to the graph snapshot window used during scoring, and the dashboard exposes the latest snapshot/current-file comparison for diagnostics.

### Suggestions And Badges

Implemented:

- local rule-based suggestions
- optional Gemini suggestions when `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set
- local `.env` support for Gemini keys
- badges:
  - `Architect`
  - `First-shot`
  - `Precise`
  - `Persistent`

Main file:

```text
tokenops/suggestions.py
tokenops/llm.py
```

Current limitation:

- No Cognee memory analysis yet.
- No durable intent extraction yet.
- Suggestions are heuristic, not deeply personalized.
- Gemini suggestions currently receive redacted aggregate context, not raw prompts.

### Dashboard

Implemented:

- FastAPI app
- embedded HTML dashboard with summary metrics, score chart, activity chart, model comparison, recent changed-node scores, intent mix, graph breakdown, scoring-window diagnostics, Cognee backend status, suggestions, badges, and profile export/profile controls
- API endpoints:
  - `GET /api/summary`
  - `GET /api/token-usage`
  - `GET /api/productivity`
  - `GET /api/quality`
  - `GET /api/profile`
  - `GET /api/cognee`
  - `GET /api/identity`
  - `GET /api/providers`
  - `GET /api/sessions`
  - `GET /api/scores`
  - `GET /api/score-details`
  - `GET /api/models`
  - `GET /api/folders`
  - `GET /api/heatmap`
  - `GET /api/usage/daily`
  - `GET /api/usage/monthly`
  - `GET /api/usage/budget`
  - `GET /api/behavior`
  - `GET /api/graph/visual`
  - `GET /api/activity`
  - `GET /api/domains`
  - `GET /api/graph-status`
  - `GET /api/suggestions`
  - `GET /api/badges`
  - `GET /api/intents`
  - `POST /api/export-profile`

Main file:

```text
tokenops/api.py
```

Current limitation:

- Dashboard is still embedded HTML instead of a bundled frontend app.
- No React/Vite app yet.
- Hosted profile publishing is not implemented yet.

### Static Profile Export

Implemented:

- `profile.json`
- `index.html`
- redacted metadata-only export

Main file:

```text
tokenops/profile_export.py
```

Export excludes:

- raw prompts
- code
- private file paths
- full logs

Current limitation:

- No hosted public profile.
- No GitHub verification.
- No share URL.

### Tests

Implemented:

- log parser test
- AST delta test
- scoring/churn test
- database/profile export test
- fixture JSONL logs

Files:

```text
tests/test_tokenops.py
tests/fixtures/claude.jsonl
```

Verification command:

```bash
python3 -m unittest discover -s tests
```

## Needs To Be Implemented Next

### 1. Real Codex Provider Support

Partially implemented because you are currently using Codex.

Implemented:

- detects Codex sessions under `~/.codex/sessions`
- parses Codex `session_meta`, `turn_context`, `event_msg.user_message`, and `event_msg.token_count`
- extracts referenced files from Codex `exec_command`, `apply_patch`, and `patch_apply_end` events
- normalizes Codex records as `provider = "codex"`
- includes Codex fixtures and tests
- adds `tokenops providers` and `tokenops doctor`

Still needed:

- inspect more Codex versions/formats as they change
- decide whether to include `~/.codex/history.jsonl` in default ingest or keep it opt-in

### 2. Strict Project Filtering

Partially implemented. Current ingestion skips events whose `cwd` clearly points outside the initialized project. It can also skip unknown-project events with `tokenops ingest --strict-project`.

Required work:

- improve provider-specific encoded path matching
- match using provider-specific encoded project path when available
- add real Codex and Claude fixture coverage
- inspect provider-specific encoded path conventions
- decide whether strict mode should become the default before release

Expected behavior:

```text
Ingested 4 session event(s).
Skipped 19 event(s) from other projects.
```

### OpenCode Provider Support

Implemented:

- detects OpenCode DB under `~/.local/share/opencode/opencode.db`
- detects OpenCode prompt history under `~/.local/state/opencode/prompt-history.jsonl`
- parses OpenCode `session`, `message`, and `part` tables
- uses `session.directory` for project matching
- uses session token totals from input/output/reasoning/cache fields
- extracts referenced files from OpenCode patch, file, and file-oriented tool parts
- includes OpenCode fixtures and tests
- reports OpenCode through `tokenops providers` and `tokenops doctor`

Still needed:

- improve per-prompt token and referenced-file attribution if OpenCode exposes turn-level usage in newer schemas
- inspect more OpenCode versions as its schema evolves

### 3. Better Session-To-Code Delta Mapping

Partially implemented. Current scoring maps new code nodes to unscored sessions using referenced files, prompt file mentions, and symbol mentions instead of assigning all delta to the latest session.

Still needed:

- use timestamps to map code deltas to narrower per-session windows
- support multiple projects cleanly

Better model:

```text
session starts -> before snapshot
session ends -> after snapshot
delta -> that session
```

### 4. Cognee Integration

Partially implemented.

Implemented:

- optional `cognee` dependency group
- validated with Cognee 1.2.2 in a local virtualenv
- Cognee adapter using current `CodeFile`, `FunctionDefinition`, and `ClassDefinition` schema objects
- stable normalization into TokenOps node shape
- visible `tokenops cognee` command
- dashboard Cognee Graph Backend panel
- Cognee Cloud readiness status using `COGNEE_SERVICE_URL` and `COGNEE_API_KEY`
- guarded `tokenops cognee-push` wrapper for Cognee Cloud dataset publishing
- profile payload includes public graph backend metadata
- Python AST fallback remains default when Cognee is unavailable
- tests with fake Cognee output
- forced Cognee backend snapshot was run against this repo and returned stable TokenOps nodes

Still needed:

- inspect Cognee's LLM-backed `extract_graph_from_code` path with an API key if deeper semantic graph extraction is needed
- expand normalization beyond Python when we add TypeScript/JavaScript, Go, and Rust parsers
- add fixture tests from real Cognee output

Target internal node shape:

```python
{
    "node_id": "...",
    "node_type": "function|class|module|api_endpoint|interface",
    "name": "...",
    "file_path": "...",
    "line": 12,
    "weight": 1,
}
```

### 5. Intent Extraction

Partially implemented.

Implemented:

- local heuristic intent extraction
- optional Gemini intent classification behind `TOKENOPS_GEMINI_INTENTS=1`
- stored intent action, target, scope, task type, and confidence in SQLite
- intent summary API at `GET /api/intents`

Still needed:

- use intent more deeply for churn and domain breakdown
- add real prompt classification evaluation fixtures

Local-first rule:

- app must still work without an API key
- raw prompts are sent only when `TOKENOPS_GEMINI_INTENTS=1` is set

Current Gemini baseline:

- default model: `gemini-3.5-flash`
- API key env vars: `GEMINI_API_KEY` or `GOOGLE_API_KEY`
- model override: `TOKENOPS_GEMINI_MODEL`
- dashboard suggestions send redacted aggregate metrics only

### 6. Account And Identity

Implemented locally:

- optional GitHub identity
- saved GitHub OAuth client id for normal browser/device login
- `tokenops login github --username <user>` for unverified local identity
- `tokenops login github --token "$GITHUB_TOKEN"` for one-time API verification
- `tokenops login github --client-id <client-id>` for one-time browser login setup
- `tokenops login github` for normal browser/device login after setup
- `tokenops whoami`
- `tokenops logout`
- dashboard identity display
- dashboard provider health panel
- dashboard token usage panel with observed, scored, ignored, and estimated token buckets
- dashboard productivity estimate with component breakdown and confidence label
- dashboard quality checks and Git signals panels
- dashboard activity heatmap, compact model drilldowns, and folder token usage
- AI coding observability sections for usage, budget, behavior, models, graph, and quality
- profile export includes public GitHub identity metadata when connected

Current limitation:

- no hosted TokenOps account yet
- no profile publishing yet
- no token is stored for later publish operations
- GitHub OAuth app client id still needs to be provided until TokenOps has an official registered app

Why GitHub first:

- better developer identity
- stronger proof-of-work story
- can connect profile to public developer presence
- more relevant than Gmail for this product

Account behavior:

- local dashboard works without login
- `tokenops login github` is optional
- exported profile can include verified GitHub username
- hosted profile later can use GitHub identity

Future commands:

```bash
tokenops publish-profile
```

Gmail/Google can be added later for broader login, but GitHub should come first.

### 7. Hosted Public Profiles

Not implemented yet.

Current export is static local HTML.

Required work:

- backend service for `tokenops.sh`
- GitHub OAuth
- profile upload endpoint
- metadata-only upload validation
- public page at `/u/<username>`
- profile visibility controls

Privacy rule:

- never upload raw prompts or code
- upload only score metadata, badges, trend, activity summary, and domain summary

### 8. React Dashboard

Current dashboard is a finished embedded-HTML MVP.

Future work:

- add Vite/React app
- add Recharts
- add provider health panel
- add richer sessions table filters

Important UX:

- this should be a tool dashboard, not a marketing page
- dense, clear, operational UI

### 9. Multi-Language AST Support

Current AST support is Python only.

Options:

- Cognee for broader graph support
- tree-sitter fallback
- language-specific parsers

Priority languages:

1. Python
2. TypeScript/JavaScript
3. Go
4. Rust

### 10. Packaging And Release

Partially implemented.

Required work:

- finish package metadata
- add license
- add `.gitignore`
- add CI
- test install in clean virtualenv
- publish to TestPyPI
- publish to PyPI

## Suggested Next Build Order

1. React dashboard.
2. GitHub login.
3. Hosted public profiles.
4. Broader provider fixtures.
5. Deeper Cognee memory analysis.

## Current Honest Product State

TokenOps is currently a functional local prototype, not a finished product.

It proves:

- local log ingestion
- local persistence
- local code structure diffing
- local efficiency scoring
- local dashboard
- safe static profile export

It still needs:

- deeper Codex referenced-file extraction for your current workflow
- deeper Cognee memory analysis for the planned differentiator
- better session/change attribution
- optional GitHub identity
- hosted public profile infrastructure
