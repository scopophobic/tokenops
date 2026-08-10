# TokenOps Roadmap Implementation Status

Source plan: `TokenOps_Product_and_Business_Roadmap.md`.

Last reconciled with the repository: **2026-07-30**.

The roadmap intentionally spans several releases. Implementation follows its
required dependency order: accuracy, evidence, work units, insights, cloud,
then enterprise controls. This status file distinguishes working code from
planned work so the product does not promise unfinished capabilities.

## Current release health

| Area | Status | Evidence |
|---|---|---|
| Accuracy foundation | Complete for Local v2 | Project isolation, raw records, parser health, usage provenance, explicit unknown attribution |
| Solo onboarding and dashboard | Substantially complete | Setup detection, work-unit-first dashboard, project/period scope, local APIs, terminal and profile views |
| Automatic work units | Working, with advanced correction gaps | Automatic grouping, detail/timeline, confidence, audited field correction; merge/split remain |
| Repository evidence | Working for the local tree | Branch, HEAD, dirty-file type, structural snapshots, and before/after file hashes |
| Personal insights | Initial deterministic rules working | Outcome, validation, scope, attribution, inactivity, cost, comparison, and provider-health recommendations where supported |
| Privacy and ownership | Working locally | Privacy modes, retention purge, project export, and deletion |
| Organization Cloud | Not started | Requires deployed tenant isolation, synchronization, credentials, and product validation |
| Automated tests | Passing | 57 tests passed on 2026-07-30; one upstream TestClient deprecation warning |

## Implemented in TokenOps Local v2

- Real `projects` table with repository metadata and settings.
- `project_id` on sessions, snapshots, nodes, scores, intents, and validations.
- Project-scoped ingestion, scoring, summaries, usage, models, behavior,
  snapshots, quality, profiles, and dashboard APIs.
- `tokenops project add`, `list`, `switch`, and `remove`.
- Raw-event ledger with provider IDs, category, source position, parser
  version, payload, and import timestamp. Records are append-only during normal
  collection, but explicit retention and strict-metadata policies may purge or
  redact them.
- Versioned provider parser-health records and API.
- Usage provenance: provider exact, calculated input/output, tokenizer
  estimate, word estimate, and unknown.
- Exact/estimated/unknown token totals and coverage percentages.
- Unmatched structural changes remain unattributed; latest-session fallback is
  removed.
- Persisted attribution evidence and coverage summary.
- Validations bound to project, latest session, snapshot, and Git commit.
- Validation types and stale-snapshot state.
- Current-calendar-month budget calculation.
- Full-year calendar label corrected.
- Overall observed usage includes zero-change and unscored sessions.
- Honest terminology aliases for structurally evidenced and missing-evidence
  usage.
- Python AST is the default; Cognee is optional and experimental.
- Work-unit-first product navigation: Overview, Work, Insights, Usage, Models,
  Data Health, and Settings, with a persistent project selector.
- Outcome-first Overview with deterministic narrative, no more than four
  headline metrics, Needs Attention, recent work, bounded trends, and compact
  data quality.
- Period controls for today, last 7 days, last 30 days, current calendar month,
  and a custom range, with explicit comparison periods.
- Local activity timeline from preserved agent events and validation records.
- `tokenops setup` detection for providers, Git, languages, and likely
  validation commands.
- Landing-page claims revised to observed activity instead of proof of shipped
  work or developer productivity.
- All-project collection with `tokenops collect` and default `watch`; project
  isolation remains explicit throughout storage and APIs.
- Git observations with branch, commit, dirty-file type, and before/after
  SHA-256 file hashes.
- Automatic work units grouped by provider-session identity, file overlap, or
  nearby same-directory evidence, plus user-correctable fields.
- Evidence-backed high-context, broad-scope, repeated-context, and missing-
  validation recommendations.
- Observational model outcomes with an explicit uncontrolled-task warning.
- `local_full` and `strict_metadata` modes, raw-event retention, purge,
  project JSON export, and project-data deletion.
- Dedicated work-unit detail with usage, activity, change, validation,
  delivery, rework, evidence timeline, grouping explanation, and audited
  title/status/outcome correction.
- Deterministic Insights screen with resolved and dismissed state.
- Outcome-connected Usage, category-gated Models, full Data Health, privacy
  Settings, and trustworthy low-data states.
- TypeScript React source and a fully local production bundle without a remote
  module-CDN runtime dependency.

## Partially implemented

- Multi-project support: core records and APIs are isolated and the dashboard
  supports project or all-project scope; repository-area attribution remains
  approximate where provider paths are incomplete.
- Raw OpenCode storage: JSONL records are preserved before normalization;
  OpenCode SQLite currently preserves structured normalized rows rather than a
  replayable dump of every source table row.
- Validation association: checks bind to the latest local evidence context,
  but automatic test-count extraction and file-level invalidation are not yet
  implemented.
- Provider health: parser versions, processed/skipped/unknown counts, errors,
  and states exist; delayed-state timing still needs a background service.
- Activity timeline includes raw events, validations, and Git observations.
  Hosted pull-request and CI states still require external integrations.
- Work-unit correction supports audited title, status, task type, outcome, and
  backend boundary fields. Manual merge/split and the visual boundary editor
  remain.
- Personal insights are evidence-backed but currently use a small deterministic
  rule set; rework-cycle, stale-context, and outcome-aware insight quality need
  deeper evidence.
- Model comparison is observational and category-gated with sample thresholds.
  It does not yet control for task difficulty inside a category or validation
  strength.

## Immediate roadmap — next development cycle

1. Add an **upload/import-date calendar**:
   - browse days with imported raw events, created work units, snapshots, and
     validations;
   - distinguish provider activity time from TokenOps import time;
   - select a date and filter the corresponding records;
   - add empty, loading, and invalid-date states;
   - cover the database query, API, and dashboard interaction with tests.
2. Add merge, split, attribution correction, and a visual boundary editor on
   top of the separate correction audit.
3. Capture normalized patch/diff events and link validation to relevant file
   snapshots for higher-confidence rework cycles.
4. Associate work units with commits only when temporal, patch, or user
   evidence supports the association.
5. Add file-level validation invalidation and broader test-result parsing.
6. Begin Tree-sitter support for the first non-Python languages after the
   evidence UI above is stable.

## Remaining local depth

- Tree-sitter multi-language structural categories and deletions.
- Line-level provider patch provenance beyond currently preserved raw events,
  referenced paths, and working-tree hashes.
- Git push, pull-request, revert, and CI events.
- Deeper rework-cycle and stale-context detection.
- Task-controlled model comparison.
- File-level validation invalidation and broader test-count parsing.
- Fine-grained repository-area attribution when provider paths are incomplete.
- Weekly personal reports and date-based export slices.

## Deferred product work

The following are valuable but should not interrupt the immediate local
evidence roadmap:

- hosted GitHub pull-request and CI ingestion;
- Jira, Linear, Slack, and GitLab integrations;
- organization synchronization and administration;
- paid-plan enforcement and billing;
- enterprise identity and deployment controls.

## Later products—not implemented

- Organization Cloud ingestion and dashboards.
- Teams, budgets, policies, alerts, reports, and organization RBAC.
- GitHub organization, Slack, Jira, Linear, GitLab, and CI integrations.
- Billing and paid plans.
- Enterprise SSO, SCIM, SIEM, data residency, private cloud, and SLAs.

These require deployment, tenant isolation, external credentials, product
decisions, and customer validation. Placeholder screens would not satisfy the
roadmap's exit criteria and are therefore not presented as implemented.

## Definition of “Local v2 complete”

Local v2 means the repository can collect supported local agent activity across
registered projects, preserve provenance, compare it with local code and Git
evidence, form inspectable work units, record validation, generate bounded
recommendations, and give the user privacy/export/delete controls.

It does **not** mean every provider action is causally attributable, every
language has structural analysis, hosted development systems are connected, or
the organization/enterprise product exists.
