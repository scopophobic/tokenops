# TokenOps Scoring Math

This document explains the current TokenOps efficiency calculation, why each mathematical choice exists, and where the model is intentionally conservative.

## Goal

TokenOps is not a token counter. A token counter answers:

```text
How many tokens did this work cost?
```

TokenOps tries to answer:

```text
How much durable code structure did those tokens produce?
```

The score is therefore based on three things:

- structural code change
- token cost
- churn from repeated work in the same scope

The current implementation lives mainly in:

```text
tokenops/ast_graph.py
tokenops/scoring.py
tokenops/cli.py
tokenops/db.py
```

## Core Formula

For one scored session, TokenOps now treats graph change as evidence, not proof of good work:

```text
output_evidence = capped_diminishing(weighted_delta)
raw_efficiency = output_evidence / max(total_tokens, 1)
adjusted_efficiency =
  raw_efficiency
  * quality_proxy
  * relevance_multiplier
  * maintainability_multiplier
  * token_pressure_multiplier
score = min(100, round(adjusted_efficiency * 100000))
```

The important change is that `weighted_delta` is no longer rewarded linearly. Larger structural changes can help up to a point, then hit diminishing returns and risk penalties.

```text
output_evidence =
  weighted_delta                         when weighted_delta <= 8
  8 + sqrt(weighted_delta - 8)           when weighted_delta > 8
```

## Variables

### `weighted_delta`

`weighted_delta` is the weighted sum of structural code nodes that were added or modified between two snapshots. It is output evidence, not quality.

Current node weights:

```python
{
    "function": 1,
    "class": 3,
    "module": 2,
    "api_endpoint": 2,
    "interface": 2,
}
```

Reasoning:

- `function = 1`: smallest normal unit of useful code structure.
- `class = 3`: classes usually represent larger design surface and have more future maintenance cost.
- `module = 2`: a new file/module is meaningful, but the current implementation does not count modified modules as shipped work.
- `api_endpoint = 2`: endpoints matter more than a private helper because they expose behavior to callers.
- `interface = 2`: interfaces/protocols shape architecture, but usually less than a full implementation class.

The values are deliberately small integers. This keeps the score explainable and prevents a fake sense of precision. A large graph delta can still be bad work, so the final score also uses quality, relevance, maintainability, and confidence signals.

### `total_tokens`

`total_tokens` is:

```text
input_tokens + output_tokens
```

When provider logs expose a total directly, TokenOps uses that. When logs do not expose token counts, TokenOps estimates locally.

For the main efficiency score, TokenOps distinguishes:

- `observed_tokens`: all provider tokens seen in logs
- `scored_tokens`: tokens from sessions that have attributed changed graph nodes
- `ignored_tokens`: tokens from scored rows with no attributed changed graph nodes

The headline score, average score, model ranking, and tokens-per-node use `scored_tokens`. `ignored_tokens` stay visible in diagnostics and token usage panels, but they do not drag down efficiency while the graph data is incomplete.

The formula uses:

```text
max(total_tokens, 1)
```

Reasoning:

- prevents division by zero
- avoids infinite scores for malformed logs
- keeps bad or incomplete provider data visible instead of crashing scoring

### `semantic_churn`

`semantic_churn` is a penalty for repeated nearby prompts that appear to touch the same scope.

Current scope detection:

- first referenced file from the session, if present
- otherwise the first file-like token in the prompt, such as `app.py`, `src/api.ts`, or `service.go`

Current churn rule:

```text
Look backward through the last 8 recent sessions.
For each consecutive prior session with the same scope, add 1 churn point.
Stop once a different non-empty scope appears.
```

The penalty multiplier is:

```text
1 / (1 + semantic_churn)
```

Examples:

```text
churn = 0 -> multiplier = 1.00
churn = 1 -> multiplier = 0.50
churn = 2 -> multiplier = 0.33
churn = 3 -> multiplier = 0.25
```

Reasoning:

- repeated correction loops should reduce efficiency
- the first repeat should hurt meaningfully
- the penalty should never become negative
- the penalty should taper smoothly instead of using arbitrary hard cutoffs

## Why Multiply By `100000`

Raw efficiency is usually tiny because tokens are large:

```text
weighted_delta / total_tokens
```

Example:

```text
5 weighted points / 50,000 tokens = 0.0001
```

A direct 0-1 score would be hard to read. TokenOps scales by `100000`:

```text
0.0001 * 100000 = 10
```

This turns typical local coding-session ratios into a readable 0-100-ish dashboard score.

Reasoning:

- keeps the UI readable
- avoids decimals for the main score
- makes "roughly useful" sessions land in visible ranges
- still allows extremely efficient sessions to cap at 100

The scaling constant is a product decision, not a law of nature. It should be recalibrated when there is enough real-world data.

## Why Cap At 100

The score uses:

```text
min(100, computed_score)
```

Reasoning:

- keeps the dashboard easy to scan
- prevents tiny low-token sessions from creating misleading huge scores
- makes the metric comparable across sessions

The raw efficiency is still stored separately as `raw_efficiency`, so detailed analysis can use the uncapped value later.

## How Code Changes Are Detected

TokenOps snapshots the project as a graph of structural nodes.

For Python today, it detects:

- modules
- functions
- classes
- route-like API endpoints
- protocol/ABC-like interfaces

Each node gets:

```text
identity_key = file_path + node_type + name
content_hash = hash of normalized AST for that node
```

A node is counted as changed when:

- it exists in the after snapshot but not in the before snapshot: `added`
- it exists in both snapshots but the content hash changed: `modified`

Modified modules are ignored in the current Python fallback because module-level hashes change whenever anything inside the file changes. Counting modified modules would double-count normal function/class edits.

## Snapshot Window

Scoring compares:

```text
latest stored snapshot -> current codebase snapshot
```

Each score row stores:

- `before_snapshot_id`
- `after_snapshot_id`
- `new_node_count`
- `weighted_delta`

This is important because a score is only meaningful if the graph comparison window is known.

Recommended workflow:

```bash
tokenops snapshot --reason feature-start
# use coding agent
tokenops ingest
tokenops score
```

If no snapshot exists when scoring starts, TokenOps creates an `auto-baseline` snapshot first. That prevents existing code from being counted as newly shipped work.

## Assigning Changed Nodes To Sessions

A score window can contain multiple unscored sessions. TokenOps assigns each changed node to the best matching session.

Current match points:

```text
+4 if session referenced files match the changed node file
+2 if prompt text mentions the changed file path or filename
+1 if prompt text mentions the changed symbol name
```

If no session has a positive match, the changed node falls back to the latest unscored session.

Reasoning:

- explicit file references are the strongest signal
- prompt file mentions are useful but weaker
- symbol mentions are useful but ambiguous
- latest-session fallback is better than dropping real code changes, but it is marked as a limitation

## Model Efficiency

Model-level efficiency groups scored sessions by:

```text
provider + model
```

For each model, TokenOps calculates:

- scored sessions
- average score
- total tokens
- total shipped node weight
- average churn
- tokens per shipped node
- confidence label

For model ranking, zero-node sessions are ignored until they have graph attribution. `tokens_per_node` is:

```text
total_tokens / nodes_shipped
```

Models with `nodes_shipped = 0` are not ranked as best.

Reasoning:

- a model should not be called efficient just because it used few tokens
- it needs shipped structural output
- models with zero shipped nodes should not be ranked as "best"

## Model Confidence

Current confidence rules:

```text
none   -> nodes_shipped <= 0
high   -> scored_sessions >= 20 and nodes_shipped >= 25
medium -> scored_sessions >= 5 and nodes_shipped >= 5
low    -> anything else with shipped nodes
```

Reasoning:

- model rankings are noisy with small samples
- both sample size and shipped output matter
- a model with many sessions but no shipped nodes should not get confidence

## Productivity Estimate

The productivity estimate is separate from AI efficiency. It is not a performance-review metric. It is a local signal that combines:

```text
20% output evidence
20% AI efficiency
25% quality signal
15% maintainability
10% task evidence
10% data coverage
```

Current component rules:

- `output evidence`: capped graph evidence, not raw code size
- `AI efficiency`: average scored-session efficiency
- `quality signal`: recorded quality checks first, then changed test files, docs, and source files from local Git
- `maintainability`: churn, diff breadth, line volume, and test presence
- `task evidence`: number of proven sessions with graph output
- `data coverage`: proven sessions divided by observed sessions

Reasoning:

- productivity needs more than token efficiency
- quality and task evidence should matter
- passing local checks are stronger evidence than file-name heuristics
- confidence must stay low when most observed sessions do not have graph attribution

## Workflow Quality

Workflow quality is separate from both AI efficiency and productivity estimate. It answers: "Is this AI-assisted workflow healthy and inspectable?"

It tracks:

- `evidence_coverage`: percent of observed sessions with graph-backed output evidence
- `validated_work`: quality checks, tests, lint, typecheck, and related signals
- `rework_control`: lower when repeated same-scope churn is visible
- `workflow_focus`: whether the session mix is balanced between planning/talking and building
- `reviewability`: lower when the current diff is too broad or too large
- `token_signal`: percent of observed tokens tied to graph-backed evidence

This is designed to avoid rewarding large code output by itself.

## Zero Scores

A score of `0` usually means one of these:

- no baseline snapshot existed before scoring
- no after snapshot was stored
- provider logs had no useful token data
- no added or modified structural nodes were detected
- changed files are outside the currently supported AST language set
- changes happened before the current snapshot window

The dashboard's Scoring Window panel compares the latest stored snapshot with current files and lists recent zero-score reasons.

## Worked Examples

### Efficient Session

```text
weighted_delta = 5
total_tokens = 25,000
semantic_churn = 0

raw_efficiency = 5 / 25000 = 0.0002
adjusted = 0.0002 * 1 = 0.0002
score = round(0.0002 * 100000) = 20
```

### Same Output, More Tokens

```text
weighted_delta = 5
total_tokens = 100,000
semantic_churn = 0

raw_efficiency = 5 / 100000 = 0.00005
score = round(0.00005 * 100000) = 5
```

Same code output, four times the token cost, one quarter of the score.

### Same Output With Churn

```text
weighted_delta = 5
total_tokens = 25,000
semantic_churn = 2

raw_efficiency = 5 / 25000 = 0.0002
adjusted = 0.0002 * (1 / 3) = 0.0000667
score = round(0.0000667 * 100000) = 7
```

Same output and same token cost, but repeated same-scope correction loops reduce the score.

## Current Limitations

The current score is useful, but it is not a perfect productivity metric.

Known limitations:

- Python AST is the only built-in parser today.
- TypeScript, JavaScript, Go, and Rust need broader graph support.
- Snapshot windows are project-level, not exact per-agent-turn windows.
- Session-to-change attribution is heuristic.
- File references depend on provider log quality.
- Large refactors can score oddly if they move symbols without changing much structure.
- Deleting code is not currently rewarded, even when deletion improves quality.
- Tests, docs, and configuration changes are undercounted unless they create or modify detected structural nodes.
- The `100000` scaling constant needs calibration from real user data.

## Why This Is Still Useful

Despite the limitations, this scoring model is useful because it is:

- local-first
- explainable
- based on code structure instead of vibes
- resistant to pure token-spend vanity metrics
- able to compare model behavior only when there is shipped output
- explicit about confidence and missing data

The intent is not to declare an absolute truth about developer quality. The intent is to show whether AI coding sessions are producing durable structural output at a reasonable token cost.
# Metric interpretation

TokenOps scores are evidence-weighted engineering signals, not absolute
measurements of developer productivity. Every newly scored session persists the
following audit fields:

- attribution method (`matched`, `fallback`, or `none`)
- evidence coverage from 0–100
- quality proxy multiplier
- relevance multiplier
- maintainability/rework multiplier
- large-token-window pressure multiplier

Evidence coverage measures whether TokenOps observed direct token counts,
project cwd, referenced files, structural output, and a direct session-to-node
match. It is deliberately separate from efficiency: incomplete evidence should
lower confidence rather than silently imply poor performance.
