# TokenOps product reconstruction

## Product position

TokenOps is local-first AI engineering observability that connects coding-agent
usage to the work developers actually complete.

The local product is designed to answer five questions:

1. What work was completed?
2. Was that work validated?
3. How much AI activity was connected to it?
4. Where did rework, missing evidence, or unattributed activity appear?
5. What evidence-backed action should the developer take next?

It does not measure employee performance, rank developers, equate token volume
with productivity, or claim that correlated AI activity caused an outcome.

## Audit of the previous product

The previous dashboard mixed operational results with parser diagnostics,
calendar totals, graph scoring, provider configuration, model rankings, and
experimental formulas. The hierarchy made every card appear equally important.
Individual sessions and token volume were treated as the primary objects, while
completed and validated work was difficult to inspect.

Several results carried more precision than their evidence supported:

- uncommitted automatic work units defaulted to `in_progress`;
- universal efficiency and workflow scores combined unlike dimensions;
- raw-token model comparisons were not gated by comparable work categories;
- weak or missing attribution could still look like a complete conclusion;
- month and date controls did not consistently establish an explicit calendar
  scope;
- the checked-in React source was stale and syntactically invalid, while the
  served dashboard depended on a remote module CDN.

The repository already contained useful real evidence: provider usage, session
boundaries, project paths, file references, structural snapshots, Git state,
quality runs, work-unit grouping, and provider health. Pull-request, push,
merge, CI, line-diff-per-work-unit, and reliable function-level linkage are not
currently captured and are therefore not presented as facts.

## Revised information architecture

Primary navigation is:

- **Overview** — outcome summary, four headline metrics, important findings,
  recent work, small supporting trends, and compact data quality.
- **Work** — filterable work units and their inspectable evidence.
- **Insights** — deterministic observations and recommendations.
- **Usage** — usage provenance and outcome-connected breakdowns.
- **Models** — category-specific comparisons with sample gates.
- **Data Health** — attribution, validation, provider/parser readiness, and
  methodology.
- **Settings** — local privacy, retention, validation configuration, export,
  and deletion.

Project scope is persistent in the application header. It supports all projects,
the current project, search, and recent projects. Period controls support today,
the last 7 or 30 days, the current calendar month, and a custom range.

## Evidence model

TokenOps keeps these states separate:

- **Observed** — directly captured provider usage, commands, file references,
  validation results, Git evidence, and timestamps.
- **Inferred** — automatic work-unit grouping, category, rework indication,
  likely attribution, and inactivity findings.
- **Estimated** — provider-cost estimates and comparisons derived from
  incomplete usage.
- **User corrected** — a correction stored in a separate audit record without
  rewriting the raw event.
- **Unattributed** — activity for which TokenOps has no defensible association.

Work-unit corrections are append-only audit records. The derived work-unit row
may be updated for the current view, but captured raw events remain unchanged.

## Metric definitions

### Completed work units

Work units with an observed or user-confirmed completed outcome. A missing
commit does not imply that a work unit is active; the state remains unknown.

### Validated work units

Completed work units with a relevant passed validation whose recorded snapshot
is not stale relative to the work unit. Missing validation is unavailable, not
zero.

### Delivery movement

Median observed workflow duration compared with a preceding period. The metric
requires at least five comparable current units and five baseline units. It is
described as movement against a personal baseline, never hours saved or causal
AI productivity.

### Tokens per validated work unit

Attributed AI tokens divided by validated work units. Exact and estimated usage
provenance remains visible. The metric is unavailable when no validated work
exists.

### Rework cycle

A failed relevant validation followed by further modification and another
validation. Current event resolution can identify a conservative approximation;
the interface labels this limitation rather than claiming exact edit causality.

### Attribution coverage

Relevant activity associated through direct, likely, or user-corrected
evidence. Direct, likely, corrected, and unattributed shares are shown
separately.

### Exact usage coverage

Provider-reported tokens divided by all usage with known provenance. Estimated
and unknown usage are separate.

### Model comparison

Models are compared within a work category. Fewer than 5 comparable work units
is insufficient, 5–9 is low confidence, 10–24 medium, and 25 or more high.
TokenOps reports observed differences rather than declaring a universal winner.

## Deterministic insights

The first rules cover high-token activity without detected output, missing
validation, repeated validation failures, broad work-unit scope, stale
validation, high unattributed usage, inactive work, parser health, cost
anomalies, comparison opportunities, and early-validation patterns when the
necessary evidence exists.

Each finding contains an observation, evidence, why it may matter, a concrete
action, confidence, affected work units, and resolved/dismissed state. No LLM or
network request is needed to generate the product summary or these findings.

## Backend and schema changes

The v2 read model is implemented in `tokenops/observability.py`. It builds
period- and project-scoped Overview, Work, Insights, Usage, Models, and Data
Health responses from existing local SQLite evidence.

New local tables:

- `work_unit_corrections` — separate correction audit trail;
- `insight_feedback` — resolved and dismissed insight state.

New API routes:

- `GET /api/v2/product`
- `GET /api/v2/work-units/{work_unit_id}`
- `PATCH /api/v2/work-units/{work_unit_id}`
- `PUT /api/v2/insights/{insight_id}/state`
- `PUT /api/v2/projects/{project_id}/settings`
- `GET /api/v2/projects/{project_id}/export`

Existing collection, provider ingestion, old API routes, and local database
paths remain available.

## Deliberately deferred

The following require additional observed backend evidence and are not
fabricated:

- pushed, pull-request-opened, merged, and reverted delivery states;
- CI-provider status and commit-specific remote validation;
- exact additions/deletions and function/class changes per work unit;
- reliable prompt/tool-call counts for every provider;
- automatic merge, split, boundary editing, and granular attribution correction;
- repeated-context detection across redacted provider prompts;
- monetary comparison where model pricing or token provenance is incomplete;
- organization governance, team analytics, alerts, and cloud reporting.

The detail screen exposes supported title/status/outcome corrections and clearly
labels the unsupported correction operations.

## Validation and manual review

Automated validation:

```bash
python3 -m pytest -q
python3 -m py_compile tokenops/*.py
cd frontend
npm run typecheck
npm run build
```

Manual review routes:

- `/dashboard#overview`
- `/dashboard#work`
- `/dashboard#work/{work_unit_id}`
- `/dashboard#insights`
- `/dashboard#usage`
- `/dashboard#models`
- `/dashboard#data-health`
- `/dashboard#settings`

Review with all-project and individual-project scopes, each preset period, a
custom period, an empty database, partial provider data, and a work unit with
both failed and passed validation.

## Next highest-value improvements

1. Capture commit/branch transitions and optional local CI metadata so delivery
   and stale-validation conclusions can be commit-specific.
2. Add an event-association correction editor with automatic merge, split, and
   boundary previews while retaining raw evidence.
3. Record normalized patch/diff and validation-event linkage so rework cycles,
   structural output, and comparable work categories become higher confidence.
