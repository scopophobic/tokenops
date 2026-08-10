# TokenOps: Product, Features, Data, and Metrics

This document describes the current implementation of TokenOps as it exists in
the repository. It intentionally separates observed facts from heuristics and
avoids treating an estimate as proof.

## 1. What TokenOps is

TokenOps is a local-first observability tool for AI-assisted coding sessions.
It reads local logs from supported coding agents, stores normalized session
records in SQLite, snapshots the structure of a Python codebase, and compares
token usage with structural code changes inside a scoring window.

The most defensible product description is:

> TokenOps helps a developer inspect where coding-agent tokens were used and
> whether a nearby code-snapshot window contains attributable structural
> changes and recorded validation evidence.

TokenOps is not currently able to prove that:

- a particular agent caused every detected change;
- a change was merged, deployed, accepted, or useful;
- a developer was productive;
- one model is universally better than another;
- a structural code change is high quality;
- all tokens in a provider account were captured.

The scores are local heuristics for investigation and comparison. They are not
billing records, performance-review metrics, or verified proof of work.

## 2. Current value proposition

TokenOps currently provides the most value when a developer wants to answer:

- How many tokens are visible in my local Codex, Claude Code, and OpenCode
  logs?
- Which models, providers, days, and project folders account for those tokens?
- Which sessions have nearby Python structural changes and which do not?
- Was the attribution direct or missing?
- Did I record tests, lint, type checking, or other quality commands?
- Am I repeatedly prompting around the same file-like scope?
- Is there enough evidence to trust a model comparison, or is the sample too
  small?

Its strongest current feature is not the headline 0-100 score. It is the
combination of local token records, snapshot diagnostics, attribution details,
and explicit confidence labels.

## 3. System architecture and data flow

```text
Local agent logs
  - ~/.claude/projects
  - ~/.codex/sessions
  - OpenCode SQLite / prompt history
             |
             v
Provider-specific parsers and project filtering
             |
             v
Normalized sessions in ~/.tokenops/tokenops.sqlite3
             |
             +-------------------------+
             |                         |
             v                         v
Intent heuristic                 Code snapshot
                             Python AST by default
                             Cognee optional
             |                         |
             +------------+------------+
                          v
              Before/after structural delta
                          |
                          v
          Heuristic node-to-session attribution
                          |
                          v
       Efficiency score, confidence, diagnostics
                          |
              +-----------+-----------+
              |                       |
              v                       v
       CLI / terminal UI       FastAPI dashboard
```

### Local storage

The default application directory is `~/.tokenops`.

- `config.toml` stores the active project path, log roots, and database path.
- `tokenops.sqlite3` stores sessions, snapshots, nodes, scores, intents, quality
  checks, and the legacy waitlist table.

The database stores prompt text locally because intent extraction and
file/symbol attribution use it. Core tracking does not intentionally upload
that text, but optional integrations have different privacy behavior as
explained below.

### Current project model

The configuration has one active project path and one default SQLite database.
Project filtering uses session working directories and referenced files when
those signals are available. Events with unknown project context may be kept
unless strict filtering is enabled.

This is not yet a robust multi-project workspace database. Switching active
projects without carefully separating or resetting data can make analysis hard
to interpret.

## 4. Supported input providers

### Claude Code

TokenOps searches `~/.claude/projects` by default and parses Claude-style JSONL
records.

It attempts to capture:

- session identifier;
- timestamp;
- model, when present;
- user prompt text;
- input, output, and total tokens;
- working directory;
- referenced files;
- source log file and line.

### OpenAI Codex

TokenOps searches `~/.codex/sessions` and understands Codex session events,
including user messages, command calls, patch-related references, and
`token_count` status events.

The status command can also read local Codex rate-limit windows and
`models_cache.json`. It cannot determine an exact subscription token allowance
when Codex does not expose one in local state.

### OpenCode

TokenOps reads the OpenCode SQLite database and prompt-history JSONL from the
default OpenCode data directories. It captures model and token fields when the
database exposes them and otherwise falls back to local prompt-token estimates.

### Token estimation

When a provider does not expose token usage, TokenOps estimates prompt tokens:

```text
if tiktoken is installed:
    count with cl100k_base
otherwise:
    max(1, floor(word_count * 4 / 3))
```

An estimated prompt count is not equivalent to full provider usage. It usually
does not include the full system prompt, tool schemas, retrieved context,
hidden reasoning, cache behavior, or model-specific tokenization.

The token usage API includes `estimated_sessions` so consumers can distinguish
these rows.

## 5. Code structure snapshots

### Built-in Python AST backend

The dependable built-in backend uses Python's standard `ast` module. It scans
`*.py` files and skips common generated or dependency directories such as
`.git`, virtual environments, `node_modules`, `dist`, and `build`.

It emits these structural node types:

| Node type | Detection | Weight |
|---|---|---:|
| Module | Every successfully parsed Python file | 2 |
| Function | `def` and `async def` | 1 |
| Class | `class` | 3 |
| API endpoint | Function with a route-like decorator such as `.get` or `.post` | 2 |
| Interface | Class inheriting from something containing `Protocol` or `ABC` | 2 |

Each node has:

```text
identity_key = file_path + node_type + name
content_hash = SHA-1(normalized AST representation)
```

A node is considered added when its identity did not exist in the earlier
snapshot. A non-module node is considered modified when its identity is the
same and its normalized AST hash changed.

Modified modules are deliberately ignored because a module hash changes when a
contained function or class changes and would otherwise double-count ordinary
edits.

### What a "node" does and does not mean

The dashboard sometimes labels the weighted structural delta as "nodes
shipped." More precisely, it is a sum of weights for added or modified
structures detected between two local snapshots.

It does not prove that those structures were:

- committed;
- merged;
- deployed;
- written entirely by the coding agent;
- correct or valuable.

"Weighted structural change" or "graph evidence" is the accurate label.

## 6. Scoring window and attribution

### Snapshot window

`tokenops init` stores a baseline snapshot. `tokenops score` compares the latest
stored snapshot with the current working tree and then stores a new snapshot.

```text
latest stored snapshot -> current project snapshot
```

If no stored snapshot exists, scoring creates an automatic baseline first. If
the normal comparison finds no change, TokenOps may compare the Git `HEAD`
Python snapshot with the current Python working tree as a fallback.

A scoring window may contain several unscored sessions. It is not an exact
per-turn code diff.

The most interpretable workflow is:

```bash
tokenops snapshot --reason feature-start
# perform a focused agent task
tokenops ingest --strict-project
tokenops quality --cmd "your test or lint command"
tokenops score
```

### Assigning changed nodes to sessions

For every changed node, TokenOps scores each unscored session:

```text
+4  a referenced file matches the changed node's file
+2  prompt text mentions the changed path or filename
+1  prompt text mentions the changed symbol name
```

The positive highest-scoring session receives the node. If no session has a
positive match, the node remains explicitly unattributed.

Attribution values are:

- `matched`: at least one node had a positive file/prompt/symbol match;
- `none`: no structural change was assigned.

This is correlation inside a window, not causal proof. A human edit, another
tool, or an earlier unscored session may have caused the change.

## 7. Session-level metrics

### 7.1 Observed tokens

```text
observed tokens = sum(total_tokens for every normalized session)
```

Where available:

```text
total_tokens = provider total
```

Otherwise:

```text
total_tokens = input_tokens + output_tokens
```

If neither exists, the prompt-only estimation described earlier is used.

### 7.2 Proven and ignored sessions

The implementation uses these internal definitions:

```text
proven session  = scored row with weighted_delta > 0
ignored session = scored row with weighted_delta <= 0
proven tokens   = tokens in proven sessions
ignored tokens  = tokens in ignored sessions
```

"Proven" only means that structural graph evidence was assigned. It does not
mean proven quality or proven delivery. "Structurally evidenced" is the safer
product term.

### 7.3 Weighted delta

```text
weighted_delta = sum(weight of every added or modified node assigned to session)
```

The sum uses the node weights in section 5. It is code-structure evidence, not
code quality and not a literal node count.

### 7.4 Output evidence

Larger changes receive diminishing credit:

```text
if weighted_delta <= 8:
    output_evidence = weighted_delta
else:
    output_evidence = 8 + sqrt(weighted_delta - 8)
```

This prevents a very large patch from receiving linearly larger credit merely
because it contains more structures.

### 7.5 Semantic churn

TokenOps defines a session scope as:

1. the first referenced file, when present; otherwise
2. the first file-like token found in prompt text.

It walks backward through at most eight recent sessions. Each consecutive prior
session with the same scope adds one churn point. The walk stops at a different
non-empty scope.

```text
churn multiplier = 1 / (1 + semantic_churn)
```

This detects repeated same-file prompting, not semantic rework in the general
sense. Renames, equivalent paths, broad tasks, or provider logs without file
references can make it inaccurate.

### 7.6 Quality proxy multiplier

For the per-session efficiency score:

```text
1.08  referenced files or prompt mention tests, lint, or typecheck
0.92  referenced files are documentation files
1.00  otherwise
```

This is a prompt/path heuristic. It does not inspect whether tests passed.
Recorded quality commands affect the separate productivity and workflow
metrics, not this multiplier.

### 7.7 Relevance multiplier

```text
1.00  matched attribution
0.92  no attribution but the session has file/scope evidence
0.82  no attribution and no file/scope evidence
```

### 7.8 Maintainability multiplier

The base is the churn multiplier. Broad structural changes are then penalized:

```text
base = 1 / (1 + semantic_churn)

* 0.65  if changed nodes > 40 or weighted delta > 80
* 0.78  if changed nodes > 20 or weighted delta > 40
* 0.90  if changed nodes > 10 or weighted delta > 24
* 1.00  otherwise
```

This is a patch-size and repeated-scope risk heuristic. It does not measure
software maintainability directly.

### 7.9 Token-pressure multiplier

```text
1.00  total tokens <= 50,000
0.92  total tokens > 50,000
0.84  total tokens > 100,000
0.72  total tokens > 250,000
```

### 7.10 Raw efficiency and AI efficiency score

```text
raw_efficiency = output_evidence / max(total_tokens, 1)

adjusted_efficiency =
    raw_efficiency
    * quality_proxy
    * relevance_multiplier
    * maintainability_multiplier
    * token_pressure_multiplier

AI efficiency score = min(100, round(adjusted_efficiency * 100000))
```

The `100000` constant is a presentation calibration chosen to produce a
readable 0-100 range. It has not been statistically calibrated against verified
engineering outcomes. Scores should be compared only within similar task types
and sufficiently controlled windows.

### 7.11 Session evidence coverage

Evidence coverage is separate from efficiency:

| Evidence | Points |
|---|---:|
| Total tokens greater than zero | 25 |
| Separate input or output token fields | 15 |
| Working directory present | 15 |
| Referenced files present | 15 |
| Weighted structural delta greater than zero | 15 |
| Matched attribution | 15 |
| Fallback attribution instead | 5 |

The total is capped at 100. This metric says how much direct data supports a
score; it does not say the session was good.

### 7.12 Session confidence

The base is `low` when no scope is found. With a scope, the base is `medium`
only when the scope string contains `:`; otherwise it is `low`. The labels map
to numeric levels `none=0`, `low=1`, `medium=2`, and `high=3`.

```text
+1 level  if quality proxy >= 1.05 and relevance >= 0.92
-1 level  if relevance < 0.90 or maintainability multiplier < 0.75
```

The final level is clamped to the `none` through `high` range. Because most
normal file paths do not contain `:`, the base-confidence rule is conservative
and somewhat arbitrary.

This label is heuristic and should be read alongside the persisted attribution
and evidence-coverage fields.

## 8. Aggregate and dashboard metrics

### Latest AI efficiency

The headline AI efficiency value is the most recently created score whose
weighted delta is greater than zero. It is not the score for all observed
sessions.

### Average score

```text
average score = mean(session score where weighted_delta > 0)
```

Zero-delta rows are excluded. This means the average describes only
structurally evidenced sessions and can look optimistic when many sessions are
ignored.

### Score coverage / data coverage

```text
score coverage = round(100 * proven_sessions / observed_sessions)
```

This is one of the most important trust metrics. A strong average efficiency
score with weak coverage should not be treated as representative.

### Token signal

```text
token signal = round(100 * proven_tokens / observed_tokens)
```

It is available in the workflow API. It measures the share of observed tokens
attached to structural evidence.

### Activity heatmap

The API produces a 371-day series from scored sessions, including session
count, tokens, weighted nodes, and average score per day. The React dashboard
currently labels its calendar as 12 weeks even though the API returns a longer
series; this presentation mismatch should be fixed.

### Folder token attribution

TokenOps chooses a folder using the first usable referenced file. If no usable
file exists, it tries the session working directory relative to the active
project. Otherwise the row is `Unattributed`.

For each folder it sums tokens and sessions and reports the model and provider
with the greatest token totals. This is approximate because it assigns a whole
session to one folder.

### Behavior summary

```text
build session = weighted_delta > 0
talk session  = weighted_delta <= 0
build ratio   = 100 * build_sessions / all_sessions
```

These names are only heuristics. A planning, review, documentation, deletion,
or configuration session can be valuable while producing no detected Python
node.

The behavior API also reports high-token sessions, high-token zero-delta
sessions, average churn, and intent/action counts.

## 9. Model comparison

Model metrics group structurally evidenced sessions by `provider + model`.

For each group:

```text
scored sessions  = count(rows with weighted_delta > 0)
average score    = mean(session efficiency score)
total tokens     = sum(session tokens)
nodes shipped    = sum(weighted_delta)
average churn    = mean(semantic_churn)
tokens per node  = total_tokens / nodes_shipped
```

The label `nodes_shipped` is a weighted delta, not a literal count.

Groups are ordered by average score, then weighted delta, then lower token use.
This is not a controlled model benchmark because task difficulty, prompt style,
repository state, context size, and agent behavior can differ.

Model confidence:

```text
none    weighted delta <= 0
high    at least 20 sessions and at least 25 weighted points
medium  at least 5 sessions and at least 5 weighted points
low     any other group with structural evidence
```

Model comparisons are most useful after filtering to similar tasks. The
current UI does not yet provide that control.

## 10. Productivity estimate

The productivity estimate is a weighted heuristic, not measured productivity:

```text
20%  output evidence
20%  average AI efficiency
25%  quality signal
15%  maintainability heuristic
10%  task evidence
10%  data coverage
```

### Output evidence component

```text
0                         when weighted nodes <= 0
min(100, nodes * 5)       when nodes <= 15
min(100, round(75 + sqrt(nodes - 15) * 5)) otherwise
```

### AI efficiency component

The aggregate average session score, clamped to 0-100.

### Quality signal component

The most recent recorded checks take priority:

```text
95  latest three checks all passed
65  at least one latest check passed
25  latest checks exist but none passed
```

Without recorded checks:

```text
80  current Git diff contains a test file
55  current Git diff contains source and documentation
40  current Git diff contains source
20  otherwise
```

This is not test coverage. Quality checks are global historical records and are
not currently bound to a particular score, snapshot, commit, or session.

### Maintainability component

The component starts at 78 and adjusts for current Git diff breadth, current
line churn, average prompt-scope churn, deletions relative to insertions, and
the presence of changed test files. It is clamped to 0-100.

Exact adjustments:

```text
-25  average churn > 2
-min(18, round(churn * 8)) when 0 < average churn <= 2
-22  changed files > 30
-12  changed files > 12 and <= 30
-18  inserted + deleted lines > 2,500
-10  inserted + deleted lines > 900 and <= 2,500
+5   deletions / insertions > 1.5, when insertions > 0
+7   at least one changed test file
```

This is better described as `change risk` or `review scope` than
maintainability.

### Task evidence component

```text
task evidence = min(100, proven_sessions * 20)
```

The component reaches 100 after five structurally evidenced sessions.

### Data coverage component

```text
data coverage = round(100 * proven_sessions / observed_sessions)
```

### Productivity confidence

```text
high    proven sessions >= 20 and weighted nodes >= 50
medium  proven sessions >= 5 and weighted nodes >= 10
low     at least one proven and one observed session
none    otherwise
```

This confidence represents sample size and evidence volume, not proof that the
productivity number is correct.

## 11. Workflow quality API

`GET /api/workflow` calculates a separate workflow score. The current React
dashboard does not fetch or display this endpoint.

Components:

```text
18% evidence coverage
24% validated work
18% rework control
12% workflow focus
16% reviewability
12% token signal
```

### Rework control

```text
rework control = clamp(round(100 - average_churn * 25), 0, 100)
```

### Workflow focus

The implementation treats a 65% build-session ratio as ideal:

```text
if no sessions: 0
if build ratio <= 0: 20
otherwise: clamp(round(100 - abs(build_ratio - 65) * 1.2), 0, 100)
```

The 65% target is a product assumption, not an empirically validated optimum.

### Reviewability

Reviewability starts at 90 and is reduced for broad current diffs:

- penalties above 8, 15, and 30 changed files;
- penalties above 400, 1,000, and 2,500 changed lines;
- six bonus points if a test file changed.

### Workflow confidence

```text
none    no observed sessions
high    evidence coverage >= 60 and validated work >= 80
medium  evidence coverage >= 20 and validated work >= 55
low     otherwise
```

## 12. Quality checks and Git signals

`tokenops quality` runs `python3 -m unittest discover -s tests` by default.
Custom commands can be supplied repeatedly with `--cmd`.

For each command TokenOps stores:

- name and command;
- passed or failed status;
- exit code;
- duration in milliseconds;
- the last 4,000 characters of combined output;
- timestamp.

Commands time out after 120 seconds. They are split with `shlex` and executed
without a shell.

Git signals are calculated from the active working tree:

- changed file count from `git diff --name-only HEAD`;
- insertions and deletions from `git diff --numstat HEAD`;
- changed source, test, documentation, and configuration files;
- commits during the last seven days.

These signals describe the current working tree when the API is called, not
necessarily the historical state associated with a past AI session.

## 13. Intent classification and suggestions

### Local intent heuristic

By default, TokenOps uses prompt keywords, referenced filenames, and extensions
to classify:

- action: add, fix, refactor, test, document, design, or work;
- task type: frontend, backend, tests, docs, config, database, or other;
- target and scope;
- low, medium, or high heuristic confidence.

### Optional Gemini intent classification

If `TOKENOPS_GEMINI_INTENTS=1` and a Gemini key is configured, raw prompt text
up to 4,000 characters may be sent to Gemini for intent classification. Full
paths are reduced to file names and source code is not intentionally included,
but prompt text itself may contain sensitive information.

### Suggestions

Without Gemini, local rules generate basic suggestions for repeated scope,
tokens without structural output, high-efficiency sessions, or insufficient
data.

With a Gemini key, aggregate summaries and redacted recent-session metadata can
be sent for suggestion generation. Raw prompts and full file paths are excluded
from that suggestion payload.

## 14. Budget and plan metrics

The API can estimate cost using environment variables:

```text
estimated cost USD = observed_tokens / 1,000,000 * configured price per million
```

The default price is USD 3 per million tokens unless
`TOKENOPS_USD_PER_1M_TOKENS` is set. Optional token and USD budgets come from
`TOKENOPS_MONTHLY_TOKEN_BUDGET` and `TOKENOPS_MONTHLY_USD_BUDGET`.

This is a rough blended estimate. It does not account for provider-specific
input/output prices, caching, reasoning tokens, service tiers, or historical
price changes. The current implementation also uses all observed database
tokens for the budget total rather than filtering to the current calendar
month, despite the environment variable being called a monthly budget.

Codex plan status is separate. It reads rate-limit percentages, reset times,
credits when present, and visible models from local Codex state.

## 15. Profiles, badges, and identity

TokenOps supports an optional local GitHub identity through username storage,
token verification, or GitHub device login. Network access occurs during public
verification or OAuth flows.

A static profile export includes aggregate metrics, recent score rows, model
summaries, folder summaries, badges, and graph-backend status. It intentionally
excludes prompt text and source code.

Current badges are rule-based:

- `Architect`: at least 10 weighted structural points;
- `First-shot`: at least 60% of score-series rows have churn no greater than 1;
- `Precise`: average efficiency score at least 60;
- `Persistent`: at least five scored sessions.

These badges are product gamification, not external credentials or verified
engineering achievements.

## 16. Cognee: current role and recommendation

### What Cognee is generally for

Cognee is an open-source memory and knowledge-graph system for AI agents. Its
current public API centers on storing and retrieving persistent information
with operations such as `remember`, `recall`, `forget`, and `improve`. That is
useful when a product needs semantic memory, graph-backed retrieval, or context
shared across agent sessions.

Official project: <https://github.com/topoteretes/cognee>

### What Cognee does inside TokenOps today

Cognee is an optional dependency. In `auto` mode TokenOps tries it first and
falls back to the built-in Python AST backend if no nodes are returned.

The adapter currently:

- looks for a callable `cognee.codify`;
- otherwise creates Cognee `CodeFile`, `FunctionDefinition`, and
  `ClassDefinition` schema objects from the same built-in Python AST scan;
- normalizes those objects back into TokenOps' own node schema;
- exposes status and optional Cognee Cloud push commands.

The actual scoring, snapshot diff, attribution, SQLite storage, dashboard, and
metrics are TokenOps code. They do not require Cognee.

TokenOps does not currently use Cognee's distinguishing memory features:

- no `remember` pipeline for coding sessions;
- no `recall` or semantic search in the dashboard;
- no retrieval of similar past tasks;
- no graph query used in the score;
- no semantic relationship data beyond basic structural normalization;
- no demonstrated end-to-end connection between a scoring snapshot and the
  dataset passed to `cognee-push`.

### Do you need Cognee?

No, not for the current product. The built-in Python AST backend already
provides the structural nodes required by the scorer with fewer dependencies
and more predictable behavior.

Recommended product decision:

1. Keep the native AST backend as the default and source of truth.
2. Remove Cognee from the main landing-page value proposition.
3. If the hackathon submission must preserve it, keep it as an optional,
   explicitly experimental integration.
4. Keep Cognee only if TokenOps adds a real memory use case, such as retrieving
   similar past tasks, remembering successful prompt/validation patterns, or
   answering semantic questions across session history.

### Better-fit alternatives

For the current graph-delta use case, no external memory system is required.

- **Python-only MVP:** keep the standard-library `ast` implementation.
- **Multi-language syntax and structural deltas:** use Tree-sitter. It provides
  parsers and queryable syntax trees across many languages, including changed
  syntax ranges. Official documentation:
  <https://tree-sitter.github.io/tree-sitter/using-parsers/>.
- **Definitions, references, implementations, and language-aware dependency
  attribution:** consume SCIP indexes. SCIP is a language-agnostic code
  intelligence protocol with indexers for Python, TypeScript, Java, Rust,
  C/C++, and other languages. Official project:
  <https://github.com/scip-code/scip>.
- **Persistent semantic memory and retrieval:** Cognee becomes relevant here,
  but only after TokenOps defines a concrete recall workflow and measures that
  it improves user decisions.

Tree-sitter and SCIP solve different layers. Tree-sitter is the pragmatic next
step for recognizing structures in more languages. SCIP is heavier but better
when accurate symbol relationships matter.

### Local v2 evidence and work-unit calculations

Each scoring/collection pass reads Git without changing the repository:

```text
branch       = git branch --show-current
commit       = git rev-parse HEAD
dirty files  = git status --porcelain=v1 --untracked-files=all
before hash  = SHA-256(git show HEAD:path), when the path exists at HEAD
after hash   = SHA-256(current file bytes), when the path exists now
```

The stored change type is `added`, `modified`, `deleted`, or `renamed`.
Provider command, patch, and file-reference events are also preserved in
`raw_events`. Current line-level attribution still comes from referenced paths
and structural-node matching rather than replaying every patch body.

Sessions join the same automatic work unit when at least one of these is true:

1. provider and provider session ID match;
2. their referenced-file sets overlap;
3. their working directory matches and the adjacent events are at most 30
   minutes apart.

Time alone is never enough. A provider-session-only unit receives approximately
`0.95` grouping confidence, a file-connected unit `0.80`, and a weaker
same-directory unit `0.55`. Titles come from the last prompt's first nine words,
then the first filename, then the provider name. Users may correct title,
status, task type, and outcome; corrected units are marked `source=user` and
are not overwritten by the next automatic rebuild.

The current branch is useful grouping context, but the current `HEAD` is not
automatically assigned to historical units. Commit association remains blank
until direct temporal/patch evidence or a user correction exists.

Current deterministic insight rules are:

| Insight | Trigger | Confidence |
|---|---|---|
| High context/no structural change | at least 50,000 work-unit tokens and no attributed structural outcome | high |
| Broad scope | at least 12 referenced files | medium |
| Repeated connected context | at least four sessions in one work unit | medium |
| Missing validation | at least one work unit and zero stored quality checks | high |

Each insight stores the observed evidence, why it may matter, a proposed next
action, and confidence. These are recommendations, not claims of developer
performance.

Observed model outcomes report sessions, tokens, weighted structural delta,
average experimental score, and average evidence coverage. The normalized
display field is:

```text
weighted delta per 10k tokens = weighted_delta / total_tokens * 10,000
```

It is not a controlled benchmark: task type, difficulty, developer, provider
settings, and validation quality can differ between rows.

## 17. Current commands

| Command | Current behavior |
|---|---|
| `tokenops init PATH` | Save active project configuration and baseline snapshot |
| `tokenops ingest` | Parse supported local logs and insert new sessions |
| `tokenops resync` | Rebuild derived state and score configured log data |
| `tokenops collect` | Ingest and score every registered project once |
| `tokenops project add/list/switch/remove` | Manage isolated local projects |
| `tokenops snapshot` | Store a current structural snapshot |
| `tokenops score` | Attribute current snapshot delta to unscored sessions |
| `tokenops watch` | Repeatedly ingest and score |
| `tokenops summary` | Print core aggregate metrics |
| `tokenops terminal` / `tui` | Render terminal metrics, optionally refreshing |
| `tokenops quality` | Run and record validation commands |
| `tokenops providers` | Inspect default provider log roots |
| `tokenops doctor` | Inspect configuration, graph mode, and project matching |
| `tokenops status` | Show local usage and Codex rate-limit/model state |
| `tokenops dashboard` | Serve the landing page and local dashboard |
| `tokenops export-profile` | Write redacted profile JSON and HTML |
| `tokenops privacy show/set/purge` | Configure and apply local privacy policy |
| `tokenops data export/delete` | Export or delete project-scoped local data |
| `tokenops login github` | Store or verify an optional GitHub identity |
| `tokenops cognee` | Show optional Cognee status |
| `tokenops cognee-push` | Attempt an optional Cognee Cloud dataset push |

## 18. Dashboard and API features

The dashboard currently presents:

- latest and average structurally evidenced efficiency;
- productivity estimate and confidence;
- observed, scored, and ignored token totals;
- session coverage;
- efficiency trend;
- token calendar;
- folder token attribution;
- model comparison and confidence;
- graph-backend and snapshot diagnostics;
- recorded quality checks and current Git signals;
- provider health;
- intent, structural-domain, and score diagnostics;
- local/static profile export.
- automatic work units with grouping confidence;
- evidence-backed actions with impact and recommendation;
- Git branch, commit, and hashed working-tree evidence;
- privacy mode and retention state;
- observational model outcomes with comparison caveats.

The API additionally exposes usage by day and month, budget estimates, Codex
plan status, workflow quality, behavior details, graph visualization data,
activity, badges, and suggestions. Some of these endpoints are not currently
shown in the React dashboard.

### API endpoint inventory

| Endpoint | Data provided |
|---|---|
| `GET /api/summary` | Latest/average efficiency and aggregate evidenced usage |
| `GET /api/token-usage` | Observed, evidenced, ignored, estimated, and per-model tokens |
| `GET /api/productivity` | Composite estimate, components, confidence, Git and quality data |
| `GET /api/workflow` | Workflow composite, component metrics, confidence, insights |
| `GET /api/quality` | Recorded check totals and latest check metadata |
| `GET /api/profile` | Profile-safe aggregate payload |
| `GET /api/identity` | Optional local GitHub identity status |
| `GET /api/project` | Active project name and path |
| `GET /api/projects` | Registered isolated local projects |
| `GET /api/parser-health` | Versioned provider parser diagnostics |
| `GET /api/timeline` | Append-only local agent events and bound validations |
| `GET /api/evidence` | Git observations and working-tree file hashes |
| `GET /api/work-units` | Automatic and corrected task-level activity groups |
| `PATCH /api/work-units/{id}` | Correct work-unit title, status, type, or outcome |
| `GET /api/insights` | Recommendations with evidence and confidence |
| `GET /api/model-outcomes` | Observed model outcomes with task-control warning |
| `GET /api/privacy` | Active project privacy settings |
| `PUT /api/privacy` | Update and immediately apply privacy settings |
| `GET /api/cognee` | Optional graph-adapter and Cloud configuration status |
| `GET /api/sessions` | Latest normalized local session records |
| `GET /api/providers` | Provider roots, availability, and project-match counts |
| `GET /api/scores` | Chronological structurally evidenced score series |
| `GET /api/score-details` | Recent score audit fields and explanations |
| `GET /api/models` | Grouped model signals and confidence |
| `GET /api/folders` | Approximate folder token buckets |
| `GET /api/usage/daily` | Daily input, output, total tokens, and session count |
| `GET /api/usage/monthly` | Calendar-month input, output, total tokens, and sessions |
| `GET /api/usage/budget` | Environment-configured budget and blended cost estimate |
| `GET /api/usage/plan` | Budget estimate plus local Codex plan/rate-limit status |
| `GET /api/activity` | Scored-session count per day |
| `GET /api/heatmap` | 371-day scored activity series |
| `GET /api/behavior` | Build/talk heuristic, churn, task and action summaries |
| `GET /api/domains` | Counts of node types in the latest snapshot |
| `GET /api/intents` | Grouped task-type and action classifications |
| `GET /api/graph-status` | Latest snapshot, live delta, and zero-score diagnostics |
| `GET /api/graph/visual` | File-to-structure `contains` nodes and links |
| `GET /api/suggestions` | Local-rule or optional Gemini suggestions |
| `GET /api/badges` | Rule-based profile badges |
| `POST /api/export-profile` | Generate profile JSON and HTML |
| `POST /api/waitlist` | Legacy local waitlist record insertion |
| `GET /api/waitlist` | Legacy waitlist count and recent rows |

## 19. Privacy and network behavior

### Local by default

Core parsing, SQLite storage, Python AST scanning, scoring, dashboard serving,
quality commands, and static profile generation run locally.

### Data stored locally

- prompt text;
- token counts;
- provider and model;
- working directory and referenced paths;
- structural node names and file paths;
- score and attribution records;
- quality command output;
- optional identity metadata.
- raw provider events, repository observations, file hashes, work units, and
  generated evidence-backed insights.

`strict_metadata` replaces stored prompts with `[redacted]` and raw payloads
with `{}`. `retention_days` removes older raw events when collection or
`tokenops privacy purge` applies the policy. `tokenops data export` and
`tokenops data delete` provide project-level portability and deletion.

### Features that can use the network

- GitHub public verification and device login;
- Gemini suggestions when an API key is present;
- opt-in Gemini intent classification;
- Cognee Cloud push;
- Cognee behavior itself, depending on its configuration and pipeline.

The UI and documentation should not make an unconditional "nothing leaves your
machine" claim while these optional features exist. The accurate statement is
"core tracking is local; network integrations are optional and disclosed."

## 20. Known limitations

- Built-in structural analysis supports Python only.
- Session-to-change attribution is heuristic and file/prompt-evidence based.
- Unmatched structural changes remain explicitly unattributed.
- Deletions are not rewarded, even when they improve the codebase.
- Module-level code, configuration, docs, styles, SQL, and non-Python work are
  undercounted by the main structural score.
- Quality records bind to project, snapshot, commit, and latest session, but
  are not invalidated at individual-file granularity.
- Current Git signals are mixed with historical aggregate session metrics.
- Provider log formats are unofficial integration surfaces and may change.
- Prompt-only token estimates omit substantial model context.
- Cost is a configurable blended estimate, not a provider bill.
- Cost remains a configurable blended estimate even though budget usage is
  restricted to the current calendar month.
- The productivity and workflow formulas contain uncalibrated product
  assumptions and hard-coded thresholds.
- Model comparison does not control for task type or difficulty.
- Storage and collection are project-isolated, but browser project switching
  is not interactive yet.
- Public profile language and badges can imply more verification than the data
  supports.
- Cognee does not currently add semantic memory or retrieval to the user
  experience.

## 21. Landing-page claims: safe wording

Prefer claims such as:

- "Inspect local coding-agent token usage."
- "Compare usage with nearby Python structural changes."
- "See which changes have direct file evidence and which remain unattributed."
- "Record tests, lint, and other local quality commands."
- "Compare model signals with visible confidence and sample size."
- "Core tracking stays local; optional integrations are disclosed."

Avoid or qualify claims such as:

- "prove what shipped";
- "measure developer productivity";
- "know exactly where every token went";
- "prove AI caused the code";
- "measure maintainability";
- "the best model";
- "all source always stays local";
- "graph-backed proof of work."

Safer replacements are "structural evidence," "change-risk heuristic,"
"observed local tokens," "model signal," and "estimated workflow health."

## 22. How to improve the product's real value

The best improvement is not another composite score. It is a more trustworthy
event trail that helps a developer diagnose wasted AI effort.

### Priority 1: Build a session evidence ledger

For every session, show:

- provider, model, exact versus estimated token status;
- task/prompt summary;
- commands and patch files observed;
- files and symbols changed;
- attribution reason and confidence;
- checks run and their result;
- commit or pull request association when available;
- explicit "unknown" fields instead of silent fallback.

This turns TokenOps from a score dashboard into an auditable debugging tool.

### Priority 2: Improve causal attribution

- Capture patch/tool-call events directly from each provider.
- Store file hashes before and after each session or tool call.
- Correlate timestamps, patch paths, and Git commits.
- Keep unmatched nodes unattributed and expose them for correction.
- Let users correct attribution, then use those corrections to evaluate the
  heuristic.

### Priority 3: Bind validation to work

- Associate every quality check with a snapshot ID, session ID, and Git commit.
- Record test count, failures, lint/typecheck result, and command identity.
- Show "change detected but not validated" rather than treating a global past
  check as current quality evidence.

### Priority 4: Expand structural coverage

Use Tree-sitter to add TypeScript, JavaScript, Go, Rust, Java, and other common
languages. Count tests, docs, config, SQL migrations, and deletions as distinct
evidence categories instead of forcing all useful work into Python node weight.

### Priority 5: Make comparisons fair

- Compare models within the same task type and repository area.
- Require minimum sample size before ranking.
- Display distributions and median tokens per validated task, not only an
  average composite score.
- Separate planning, review, debugging, implementation, and documentation.
- Let users tag task outcome as accepted, reverted, or abandoned.

### Priority 6: Provide actionable waste diagnostics

Examples:

- repeated context re-sending;
- large input-to-output imbalance;
- high-token sessions with no patch or command activity;
- repeated edits to the same file followed by failing checks;
- model/context choice that is expensive for a repeated task class;
- stale or irrelevant referenced files;
- sessions that should have been split into smaller tasks.

These findings are easier to trust and act on than a universal productivity
number.

### Priority 7: Fix data isolation and retention

- Add explicit projects and project IDs to every stored record.
- Support multiple projects without rewriting global config.
- Add retention, prompt-redaction, and delete/export controls.
- Default to strict project matching after onboarding explains the tradeoff.

### Priority 8: Calibrate or demote composite scores

Collect opt-in labels such as task success, accepted patch, passing checks,
revert, and user-rated usefulness. Test whether each heuristic predicts those
outcomes. Until then, show raw evidence first and place composite scores in an
experimental section.

## 23. Recommended product direction

A focused version of TokenOps could own this category:

> A local flight recorder for AI coding: sessions, tokens, patches, validation,
> and rework in one inspectable timeline.

That direction is more valuable and defensible than trying to calculate general
developer productivity. It gives users something they cannot easily see across
Codex, Claude Code, and OpenCode while staying aligned with the product's
local-first architecture.
