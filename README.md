# tokenops

TokenOps is local-first AI engineering observability that connects coding-agent usage to the work developers actually complete. It groups captured activity into inspectable work units, relates usage to engineering output, validation and delivery evidence, and keeps uncertain attribution explicitly uncertain.

The main dashboard does not present a universal productivity or efficiency score. It reports observed facts, labels inferences and estimates, and withholds comparisons when the available evidence is too weak.

## What works in this MVP

- Claude Code-style JSONL ingestion
- Codex session JSONL ingestion from `~/.codex/sessions`, including command and patch file references
- OpenCode SQLite and prompt-history ingestion from `~/.local/share/opencode` and `~/.local/state/opencode`
- Local SQLite storage under `~/.tokenops`
- Python AST snapshots for functions, classes, modules, interfaces, and route-like API endpoints
- Built-in Python AST backend with an optional experimental Cognee adapter
- Baseline snapshots at `init`, so existing code is not counted as newly shipped work
- Session scoring with token usage, added/modified graph delta, semantic churn, and snapshot-window metadata
- Model efficiency comparison with confidence labels across scored Claude, Codex, and OpenCode sessions
- Experimental workflow estimate with component breakdown and confidence label
- Local quality check recording with `tokenops quality`
- Git working-tree signals for changed files, line churn, tests/docs/source split, and recent commits
- Project-aware ingest filtering using session `cwd` when available
- Persistent multi-project registry with all-project collection and watching
- Git/working-tree evidence with branch, commit, change type, and file hashes
- Automatic work units and evidence-backed, confidence-labelled actions
- Local privacy modes, retention purge, project export, and project deletion
- Local FastAPI dashboard at `localhost:3000`
- Dashboard provider health for Claude, Codex, and OpenCode logs
- Local profile platform route at `localhost:3000/u/<username>`
- Optional Gemini-powered dashboard suggestions when `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set or present in `.env`
- Redacted static profile export with no prompts or source code

The built-in Python AST scanner is the default and source of truth. Cognee is retained only as an optional experimental adapter and is not required for scoring.
LLM features use Gemini Flash by default because this product needs cheap, low-latency insight generation.

## Install for local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Quickstart

Detect a project, available providers, languages, and validation commands:

```bash
tokenops setup /path/to/project
```

Initialize TokenOps for a project:

```bash
tokenops init /path/to/project
```

Use a custom log directory when testing with fixtures or non-default logs:

```bash
tokenops init /path/to/project --log-path /path/to/logs
```

Ingest logs once:

```bash
tokenops ingest
```

Collect all registered projects once, or keep them monitored:

```bash
tokenops collect
tokenops watch
```

Use strict project matching when reading global provider logs:

```bash
tokenops ingest --strict-project
```

Score unscored sessions against the current code snapshot:

```bash
tokenops score
```

Store a current code graph snapshot before a focused work session:

```bash
tokenops snapshot --reason feature-start
```

Refresh local project data from the configured logs without dropping session history:

```bash
tokenops resync
```

Print a terminal summary:

```bash
tokenops summary
```

Open the visual terminal dashboard (alias: `tokenops tui`):

```bash
tokenops terminal
tokenops terminal --watch
```

The terminal view shows efficiency, evidence coverage, quality, rework control,
model comparisons, and recent scored sessions. Scores are evidence-weighted
signals with confidence—not absolute measures of developer productivity.

Run and record local quality checks:

```bash
tokenops quality
tokenops quality --cmd "python3 -m unittest discover -s tests" --cmd "python3 -m py_compile tokenops/*.py"
```

Check detected provider logs:

```bash
tokenops providers
tokenops doctor
```

Run continuous ingestion and scoring:

```bash
tokenops watch
```

Open the dashboard:

```bash
tokenops dashboard
```

Then visit `http://127.0.0.1:3000` for the project landing page or
`http://127.0.0.1:3000/dashboard` for the local metrics dashboard.

The dashboard is served as a React frontend from `tokenops/static_dashboard`. The editable Vite source lives in `frontend/`:

```bash
cd frontend
npm install
npm run build
```

Open the local profile platform page:

```bash
tokenops profile
```

Optional GitHub identity:

```bash
tokenops login github --client-id your-github-oauth-client-id
tokenops login github
tokenops whoami
tokenops logout
```

The client id is saved locally and is not secret. After that first setup, `tokenops login github` opens the browser and completes GitHub device login. For local-only testing, you can still use:

```bash
tokenops login github --username yourname
tokenops login github --token "$GITHUB_TOKEN"
```

You can also put `GITHUB_CLIENT_ID=...` or `TOKENOPS_GITHUB_CLIENT_ID=...` in `.env`.

Optional Gemini suggestions:

```bash
export GEMINI_API_KEY="your-key-here"
export TOKENOPS_GEMINI_MODEL="gemini-3.5-flash"
```

You can also place those values in a local `.env` file. `.env` is ignored by git.

If no key is configured, the dashboard uses local rule-based suggestions.
Dashboard suggestions send redacted aggregate context only. If you want Gemini to classify individual prompt intent during ingest/resync, explicitly enable:

```bash
export TOKENOPS_GEMINI_INTENTS=1
```

That intent mode may send raw prompt text, but still excludes source code and full file paths.

Optional Cognee AST backend:

```bash
pip install -e ".[cognee]"
export TOKENOPS_AST_BACKEND=auto
```

Python AST is the default. Use `TOKENOPS_AST_BACKEND=auto` to opt into Cognee when installed, or `TOKENOPS_AST_BACKEND=cognee` to require Cognee output.
With Cognee 1.2.x, TokenOps uses Cognee's code graph entity schema locally; deeper LLM-backed graph extraction can be added later if needed.

Check the active graph backend:

```bash
tokenops cognee
```

Optional Cognee Cloud publishing:

```bash
export COGNEE_SERVICE_URL=https://your-cognee-cloud-instance
export COGNEE_API_KEY=ck_...
tokenops cognee
tokenops cognee-push --dataset main_dataset --mode preserve
```

Cognee is not required by the local scoring and graph-delta path. Cloud publishing remains experimental and separate from the core product.

Export a public-safe profile:

```bash
tokenops export-profile --username yourname
```

This writes `tokenops-profile/profile.json` and `tokenops-profile/index.html`.
You can also view the live local profile at `http://127.0.0.1:3000/u/<username>`.

## Scoring model

For a detailed explanation of the math and tradeoffs, see [SCORING_MATH.md](SCORING_MATH.md).

```text
raw_efficiency = weighted_delta / max(total_tokens, 1)
score = normalize_0_to_100(raw_efficiency * (1 / (1 + semantic_churn)))
```

Node weights:

```python
{
    "function": 1,
    "class": 3,
    "module": 2,
    "api_endpoint": 2,
    "interface": 2,
}
```

Semantic churn is a v1 heuristic based on repeated consecutive prompts touching the same referenced file or file-like prompt token.
When scoring a batch, TokenOps compares the latest stored code graph snapshot with the current project graph, stores the before/after snapshot ids on each score, and assigns added or modified code nodes to the unscored session with the strongest referenced-file or prompt match. Unmatched changes remain explicitly unattributed.

## Dashboard API

- `GET /api/summary`
- `GET /api/token-usage`
- `GET /api/productivity`
- `GET /api/quality`
- `GET /api/profile`
- `GET /api/cognee`
- `GET /api/identity`
- `GET /api/projects`
- `GET /api/parser-health`
- `GET /api/timeline`
- `GET /api/evidence`
- `GET /api/work-units`
- `PATCH /api/work-units/{id}`
- `GET /api/insights`
- `GET /api/model-outcomes`
- `GET /api/privacy`
- `PUT /api/privacy`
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

## User setup actions

See [USER_ACTIONS.md](USER_ACTIONS.md) for API keys and decisions that need your input.
See [HACKATHON_DEMO.md](HACKATHON_DEMO.md) for a presentation runbook.

## Tests

```bash
python3 -m unittest discover -s tests
```
