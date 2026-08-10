---
title: "TokenOps Product & Business Roadmap"
subtitle: "From local AI coding observability to organization-wide monitoring and governance"
version: "1.0"
status: "Product Planning"
---

# TokenOps Product & Business Roadmap

> **Implementation checkpoint — 2026-07-30**
>
> TokenOps Local v2 now has the accuracy foundation, persistent multi-project
> collection, local Git/file evidence, automatic work units, initial
> evidence-backed insights, observational model outcomes, and local
> privacy/export/delete controls. The repository test suite currently passes
> 52 tests.
>
> Stage C is not fully closed: manual work-unit merge/split, boundary editing,
> and a dedicated detail screen remain. Stage D is an initial deterministic
> implementation rather than a complete insight system. Organization Cloud,
> integrations, billing, and enterprise controls have not started.
>
> The next committed product slice is an upload/import-date calendar, followed
> by browser project switching, richer work-unit correction, stronger commit
> association, validation invalidation, and then multi-language structural
> analysis. See `ROADMAP_IMPLEMENTATION.md` for the repository-level status.

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Product Vision](#2-product-vision)
3. [Product Principles](#3-product-principles)
4. [Product Structure](#4-product-structure)
5. [Phase 0 — Fix the Measurement Foundation](#5-phase-0--fix-the-measurement-foundation)
6. [Phase 1 — Improve the Solo Developer Experience](#6-phase-1--improve-the-solo-developer-experience)
7. [Phase 2 — Automatic Work Units](#7-phase-2--automatic-work-units)
8. [Phase 3 — Better Code and Activity Evidence](#8-phase-3--better-code-and-activity-evidence)
9. [Phase 4 — Actionable Personal Insights](#9-phase-4--actionable-personal-insights)
10. [Phase 5 — Organization Monitoring Platform](#10-phase-5--organization-monitoring-platform)
11. [Privacy and Security Model](#11-privacy-and-security-model)
12. [Organization Roles and Permissions](#12-organization-roles-and-permissions)
13. [Integrations Roadmap](#13-integrations-roadmap)
14. [Business Model](#14-business-model)
15. [Target Customer](#15-target-customer)
16. [Pilot Strategy](#16-pilot-strategy)
17. [Development Roadmap](#17-development-roadmap)
18. [Success Metrics](#18-success-metrics)
19. [What Not to Build Yet](#19-what-not-to-build-yet)
20. [Final Positioning](#20-final-positioning)

---

# 1. Executive Summary

TokenOps should evolve into a **local-first observability platform for AI-assisted software development**.

The product should help developers and engineering organizations understand:

- how many AI tokens are being used;
- which providers and models are being used;
- which repositories and areas of the codebase are associated with that usage;
- what commands, patches, file changes, tests, commits, and pull requests followed;
- where repeated prompting, failed validation, or unnecessary context may be wasting time and money;
- how confidently TokenOps can connect AI activity with development outcomes.

The product should have two major offerings:

| Product | Primary User | Business Model |
|---|---|---|
| **TokenOps Local** | Individual developers | Free |
| **TokenOps Cloud** | Engineering teams and organizations | Paid |
| **TokenOps Enterprise** | Larger or regulated organizations | Annual contract |

The free local product should become the adoption and distribution engine. The paid organization product should provide centralized visibility, cost governance, team-level workflow analytics, policies, alerts, and integrations.

The correct implementation sequence is:

```text
Accuracy
  ↓
Evidence trail
  ↓
Automatic work grouping
  ↓
Actionable personal insights
  ↓
Organization aggregation
  ↓
Governance and enterprise controls
```

TokenOps should not begin by trying to prove developer productivity. It should first become a trustworthy record of AI usage and its nearby development activity.

---

# 2. Product Vision

## 2.1 Product Category

**AI Engineering Observability**

TokenOps should sit between AI coding tools, source-control systems, validation systems, and engineering-management workflows.

## 2.2 Core Product Statement

> TokenOps connects AI coding usage with repositories, file changes, commands, validation, commits, pull requests, cost, and rework.

## 2.3 Solo Developer Positioning

> Understand where your coding-agent tokens go and what happens after you use them.

## 2.4 Organization Positioning

> One observability and governance layer for AI-assisted software development.

## 2.5 Long-Term Product Experience

```text
AI coding tools
  - Claude Code
  - Codex
  - OpenCode
  - Cursor
  - GitHub Copilot
  - Internal agents
             |
             v
TokenOps Local Agent
  - usage ingestion
  - Git observation
  - file-change evidence
  - validation capture
  - privacy and redaction
             |
             v
Local evidence timeline
             |
             +-----------------------+
             |                       |
             v                       v
Personal dashboard          Organization Cloud
                             - teams
                             - repositories
                             - cost governance
                             - policies
                             - alerts
                             - reports
```

---

# 3. Product Principles

## 3.1 Zero Manual Tracking

Developers should not be required to:

- create tasks;
- start or stop timers;
- name every session;
- report which model they used;
- manually connect every commit;
- record every test command;
- fill in a timesheet-like workflow.

TokenOps should observe normal development activity and organize it automatically.

Manual correction controls may exist, but they should be optional.

## 3.2 Evidence Before Scores

The product should show direct evidence before presenting a composite score.

Primary evidence includes:

- exact and estimated tokens;
- provider and model;
- tool calls;
- patch events;
- files read or modified;
- commands executed;
- tests, lint, build, and type-check results;
- Git branch and commit information;
- pull-request and CI association;
- attribution method and confidence.

Scores may remain available in an experimental section, but they should not lead the product.

## 3.3 Unknown Must Remain Unknown

TokenOps should not force attribution when the available evidence is weak.

Use explicit states:

- **Directly attributed**
- **Likely attributed**
- **Unattributed**
- **User corrected**

If no strong evidence connects a file change to an AI session, leave the change unattributed.

## 3.4 Local First

The solo product should work without:

- an account;
- a cloud backend;
- source-code upload;
- full prompt upload;
- external processing.

Optional network integrations should be clearly disclosed.

## 3.5 Help Teams Improve Systems, Not Judge People

TokenOps should help organizations identify:

- expensive workflows;
- low validation coverage;
- repeated rework;
- model-selection inefficiencies;
- unapproved provider usage;
- missing visibility;
- inactive or broken agents.

It should not default to:

- developer leaderboards;
- public token rankings;
- automatic employee performance scores;
- manager-facing productivity rankings.

## 3.6 Every Metric Needs a Confidence Level

Each important metric should explain:

- what data was captured;
- what was estimated;
- what was inferred;
- how much data is missing;
- why TokenOps believes the result.

---

# 4. Product Structure

## 4.1 TokenOps Local

The local product should include:

- provider log ingestion;
- local SQLite storage;
- raw provider event storage;
- multi-project support;
- Git observation;
- file-change evidence;
- validation capture;
- automatic work-unit grouping;
- usage and cost analytics;
- personal workflow insights;
- privacy controls;
- optional organization synchronization.

## 4.2 TokenOps Cloud

The organization product should include:

- organizations and teams;
- repository and project management;
- centralized cross-provider usage;
- team and project cost allocation;
- budgets and alerts;
- validation and workflow reporting;
- policy controls;
- agent health;
- role-based access control;
- audit logs;
- GitHub, GitLab, Jira, Linear, Slack, and CI integrations.

## 4.3 TokenOps Enterprise

The enterprise layer should later include:

- SSO;
- SCIM;
- SIEM export;
- custom data retention;
- private-cloud or self-hosted deployment;
- data residency;
- dedicated support;
- service-level agreements;
- security review support;
- custom contracts.

---

# 5. Phase 0 — Fix the Measurement Foundation

This phase should be completed before building major organization analytics.

## 5.1 Introduce Proper Project Isolation

Create a real `projects` table:

```text
projects
- id
- name
- root_path
- repository_remote
- default_branch
- created_at
- last_activity_at
- settings_json
```

Add `project_id` to every relevant record:

- sessions;
- raw events;
- snapshots;
- structural nodes;
- scores;
- intents;
- validations;
- Git events;
- work units;
- insights.

Suggested commands:

```bash
tokenops project add .
tokenops project list
tokenops project switch <project>
tokenops project remove <project>
```

### Exit Criteria

- Data from different repositories cannot be mixed accidentally.
- The dashboard supports project-specific and global views.
- All derived metrics are calculated inside a project boundary.

---

## 5.2 Add an Append-Only Raw Event Store

Create:

```text
raw_events
- id
- project_id
- provider
- provider_session_id
- provider_event_id
- event_type
- event_timestamp
- source_file
- source_position
- parser_version
- raw_payload
- imported_at
```

Supported event categories should include:

```text
user_prompt
assistant_response
token_update
tool_call
tool_result
command
patch
file_read
file_write
session_start
session_end
model_change
rate_limit
unknown
```

### Benefits

- Old data can be reprocessed when parsers improve.
- Parser bugs can be fixed retroactively.
- Unknown provider events are preserved.
- Duplicate detection becomes easier.
- Provider changes are easier to diagnose.
- Normalized tables can be rebuilt safely.

---

## 5.3 Version Every Provider Parser

Track:

```text
provider
parser_version
supported_schema_version
last_successful_event
events_processed
events_skipped
unknown_events
last_error
```

Provider-health view:

```text
Claude Code
Status: Healthy
Last event: 2 minutes ago
Parsed: 2,482
Skipped: 4
Unknown: 1
Parser: 2.0.1
```

### Required States

- Healthy
- Delayed
- No recent data
- Parser warning
- Broken
- Not configured

---

## 5.4 Separate Exact and Estimated Usage

Every usage record should include a source:

```text
provider_exact
calculated_from_input_output
tokenizer_estimate
word_estimate
unknown
```

Dashboard example:

```text
Total observed tokens: 482,000

Exact:      394,000 — 82%
Estimated:   71,000 — 15%
Unknown:     17,000 — 3%
```

Cost calculations should separately label:

- provider-billed cost;
- price-based estimate;
- blended estimate;
- unknown cost.

---

## 5.5 Remove Automatic Fallback Attribution

Do not use:

```text
No match → latest session
```

Use:

```text
No match → unattributed
```

Create:

```text
attributions
- id
- project_id
- work_unit_id
- session_id
- file_change_id
- method
- confidence_score
- evidence_json
- corrected_by_user
- created_at
```

Attribution methods:

- direct patch event;
- tool file write;
- before-and-after file hash;
- commit match;
- pull-request match;
- branch and timestamp match;
- referenced-file match;
- prompt path match;
- prompt symbol match;
- unattributed.

---

## 5.6 Bind Validation to Exact Work

Create:

```text
validations
- id
- project_id
- work_unit_id
- session_id
- snapshot_id
- commit_sha
- command
- validation_type
- started_at
- duration_ms
- exit_code
- passed
- tests_total
- tests_failed
- output_excerpt
```

Validation types:

- test;
- lint;
- type check;
- build;
- formatting;
- security scan;
- manual review;
- custom.

Validation states:

- Passed
- Failed
- Running
- Stale
- Not recorded
- Not applicable

A validation should become stale when relevant files change afterward.

---

## 5.7 Fix Existing Metric and Presentation Problems

Immediate fixes:

- calculate monthly budgets using only the current calendar month;
- fix the API/dashboard calendar-range mismatch;
- replace “nodes shipped” with “weighted structural changes”;
- replace “proven session” with “structurally evidenced session”;
- replace “ignored tokens” with “tokens without structural evidence”;
- do not hide zero-change sessions from overall usage;
- separate live Git state from historical session metrics;
- move Cognee out of the main product experience;
- show exact, inferred, and unknown data separately.

---

# 6. Phase 1 — Improve the Solo Developer Experience

## 6.1 Onboarding

The desired onboarding flow:

```text
1. Install TokenOps
2. Detect supported AI tools
3. Detect Git repositories
4. Select repositories to monitor
5. Suggest validation commands
6. Select privacy settings
7. Open the dashboard
```

Example:

```bash
curl -fsSL https://tokenops.dev/install.sh | sh
tokenops setup
tokenops dashboard
```

TokenOps should automatically detect:

- Claude Code logs;
- Codex logs;
- OpenCode data;
- Git repositories;
- programming languages;
- package managers;
- test and lint commands.

Suggested validation commands:

| Detected File | Suggestions |
|---|---|
| `package.json` | `npm test`, `npm run lint`, `npm run build` |
| `pyproject.toml` | `pytest`, `ruff check .`, `mypy .` |
| `go.mod` | `go test ./...` |
| `Cargo.toml` | `cargo test`, `cargo clippy` |
| `pom.xml` | `mvn test` |
| `build.gradle` | `./gradlew test` |

---

## 6.2 Navigation

Recommended primary navigation:

```text
Overview
Activity
Usage
Insights
Models
Projects
Settings
```

### Overview

Show:

- tokens today, this week, and this month;
- exact-data coverage;
- estimated cost;
- active projects;
- validated activity percentage;
- attribution coverage;
- provider health;
- high-rework warnings.

### Activity

Show a timeline of automatically detected development activity.

### Usage

Break down by:

- provider;
- model;
- project;
- repository folder;
- day, week, and month;
- exact versus estimated;
- input versus output;
- cache and reasoning tokens when available.

### Insights

Show evidence-backed recommendations.

### Models

Compare models only within similar work categories and adequate sample sizes.

### Projects

Show project health, usage, activity, validation, and configuration.

### Settings

Include:

- privacy;
- retention;
- integrations;
- validation commands;
- provider paths;
- export;
- deletion;
- organization synchronization.

---

## 6.3 Evidence-First Dashboard

Recommended headline metrics:

```text
Last 7 days

482K tokens
$4.82 estimated cost
14 AI-assisted work units
9 validated
78% attribution coverage
3 rework warnings
```

Data-quality section:

```text
Usage coverage
82% exact
15% estimated
3% unknown

Change attribution
64% direct evidence
14% likely
22% unattributed
```

The dashboard should not lead with a universal productivity or AI-efficiency score.

---

# 7. Phase 2 — Automatic Work Units

A **work unit** is an automatically grouped set of related AI sessions, file activity, commands, validation, and Git events.

The user does not manually create it.

## 7.1 Work-Unit Data Model

```text
work_units
- id
- project_id
- generated_title
- started_at
- ended_at
- status
- grouping_confidence
- branch_name
- commit_sha
- pull_request_id
- task_type
- outcome
- source
- user_corrected
```

Relations:

```text
work_unit_sessions
work_unit_events
work_unit_files
work_unit_validations
work_unit_commits
work_unit_insights
```

---

## 7.2 Grouping Signals

### Strong Signals

- same Git commit;
- same pull request;
- same issue identifier;
- same branch;
- direct patch events touching the same files;
- explicit provider continuation events.

### Medium Signals

- overlapping files;
- same symbols;
- same validation commands;
- sessions close together;
- same working directory;
- similar prompt meaning.

### Weak Signals

- similar filename mentions;
- broad topic similarity;
- same provider;
- same model.

Sessions should never be grouped only because they occurred close together.

---

## 7.3 Boundary Detection

Start a new work unit when:

- repository changes;
- branch changes;
- a commit closes the previous activity;
- a new issue identifier appears;
- file and topic overlap becomes weak;
- a long inactivity period occurs;
- the pull request changes.

A work unit may span several AI tools:

```text
Claude investigates
Codex edits files
Claude fixes failing tests
Git commit is created
```

This should be one work unit.

---

## 7.4 Automatic Naming

Title priority:

1. pull-request title;
2. commit message;
3. issue title;
4. high-confidence local prompt summary;
5. main filenames or symbols;
6. fallback label.

Examples:

- Fix GitHub OAuth callback
- Add order cancellation flow
- Refactor token parser
- Authentication-related changes

Prompt text should not be sent to an external model by default.

---

## 7.5 Optional Correction Controls

The user may:

- rename;
- merge;
- split;
- exclude;
- correct attribution;
- mark an outcome.

These controls should be optional and used mainly when automatic grouping is wrong.

Corrections should be stored as evaluation data for improving the grouping system.

---

## 7.6 Work-Unit Detail Screen

Example:

```text
Fix GitHub OAuth callback

Time
10:05–10:52

AI usage
38,420 tokens
Claude Sonnet + Codex
3 sessions

Activity
8 prompts
5 tool calls
4 commands
3 file writes

Changes
4 files modified
2 functions changed
1 configuration update

Validation
Backend tests passed
Frontend build passed

Delivery
Commit 84bc92
Pull request #184

Attribution
High confidence
Direct patch and commit match
```

Expandable timeline:

```text
10:05 Prompt received
10:08 File read
10:14 Command failed
10:18 Patch applied
10:24 Tests failed
10:31 Patch applied
10:38 Tests passed
10:52 Commit created
```

---

# 8. Phase 3 — Better Code and Activity Evidence

## 8.1 Add Tree-sitter

Recommended language order:

1. TypeScript
2. JavaScript
3. Python
4. Go
5. Java
6. Rust

Track structural categories separately:

```text
Functions added
Functions modified
Functions deleted
Classes changed
API routes changed
Tests added
Configuration changed
Documentation changed
Dependencies changed
Database migrations added
```

Do not collapse every change into a single weighted number.

Deletions must count as valid evidence.

---

## 8.2 Git History Association

Capture:

```text
commit created
branch created
branch changed
merge performed
push detected
pull request linked
revert detected
```

Change status:

```text
Working tree only
Committed
Pushed
Pull request opened
Merged
Reverted
```

Do not call local structural changes “shipped.”

---

## 8.3 CI Integration

Start with GitHub Actions.

Capture:

- workflow;
- commit SHA;
- status;
- duration;
- failed jobs;
- test summary;
- build result;
- deployment result.

Later support:

- GitLab CI;
- CircleCI;
- Jenkins;
- Buildkite;
- Azure DevOps.

---

## 8.4 Command Activity

Capture command metadata for:

- tests;
- builds;
- lint;
- type checks;
- formatting;
- package installation;
- migrations;
- container commands;
- Git commands.

Security rules:

- redact secrets;
- redact tokens and credentials;
- do not upload full output by default;
- keep only controlled output excerpts;
- let users configure blocked commands and patterns.

---

# 9. Phase 4 — Actionable Personal Insights

Every insight should contain:

1. what happened;
2. supporting evidence;
3. why it may matter;
4. recommended action;
5. confidence level.

## 9.1 Repeated Context

Detect:

- repeated large prompts;
- repeated file sets;
- repeated project explanations;
- repeated repository context;
- identical or near-identical instructions.

Example:

> Five consecutive prompts included the same eight files. Approximately 41% of input tokens appear to come from repeated context.

Suggested action:

> Start a fresh focused session or reduce the file scope.

---

## 9.2 High-Token, Low-Activity Sessions

Detect sessions with:

- high token usage;
- no patch event;
- no file writes;
- no command execution;
- no later commit;
- no recorded outcome.

Use careful wording:

> High-token session with no detected implementation activity.

This may still represent planning, review, or research.

---

## 9.3 Rework Cycles

Detect:

```text
Edit
  ↓
Validation failed
  ↓
Edit same files
  ↓
Validation failed
  ↓
Edit same files
  ↓
Validation passed
```

Report:

- number of cycles;
- tokens per cycle;
- repeated files;
- failed checks;
- model used;
- total time.

---

## 9.4 Stale Context

Detect references to:

- renamed files;
- deleted symbols;
- old function signatures;
- outdated configuration;
- a branch that no longer matches the working tree.

---

## 9.5 Work-Splitting Suggestions

Example:

> This activity touched 19 files across frontend, backend, and database layers. Similar work may be easier to validate when split into smaller focused sessions.

---

## 9.6 Fair Model Comparison

Compare models only within the same work category.

Example:

```text
Backend bug fixes

Model A
Median tokens: 28K
First validation pass: 72%
Median rework cycles: 1
Samples: 18

Model B
Median tokens: 41K
First validation pass: 68%
Median rework cycles: 2
Samples: 7
```

Suggested confidence thresholds:

```text
Insufficient: fewer than 5 comparable work units
Low: 5–9
Medium: 10–24
High: 25+
```

---

## 9.7 Optional Outcomes

Supported outcomes:

```text
Accepted
Partially accepted
Abandoned
Reverted
Still in progress
Unknown
```

Use automatic signals first:

```text
PR merged → Accepted
Commit reverted → Reverted
Inactive uncommitted branch → Unknown
```

Manual confirmation should remain optional.

---

# 10. Phase 5 — Organization Monitoring Platform

The organization product should be a separate cloud control plane connected to local agents.

## 10.1 Organization Architecture

```text
Developer machines
      ↓
TokenOps Local Agents
      ↓
Local redaction and aggregation
      ↓
Secure Organization Ingestion API
      ↓
Event processing and storage
      ↓
Organization dashboards, alerts, policies, and reports
```

## 10.2 Recommended Initial Stack

### Local Agent

- existing Python implementation;
- local SQLite;
- background service;
- optional future Go launcher for reliability and updates.

### Cloud Backend

- FastAPI;
- PostgreSQL;
- Redis;
- background task queue;
- object storage for exports;
- React and TypeScript frontend.

Do not introduce complex analytical infrastructure until real usage requires it.

---

## 10.3 Organization Data Model

```text
organizations
teams
organization_members
team_members
projects
repositories
agents
providers
organization_events
work_units
usage_records
validation_records
policy_violations
budgets
alerts
integrations
audit_logs
exports
billing_accounts
```

Every cloud record must include `organization_id`.

Tenant isolation must apply to:

- database queries;
- cache keys;
- object storage;
- background jobs;
- exports;
- audit logs.

---

## 10.4 Organization Onboarding

```text
1. Create organization
2. Connect GitHub or GitLab
3. Import teams and repositories
4. Configure privacy policy
5. Generate installation token
6. Install agents
7. Verify incoming data
8. Configure budgets and alerts
```

Example:

```bash
tokenops org join --token <installation-token>
```

Future deployment options:

- Homebrew;
- Windows installer;
- Linux packages;
- MDM;
- bootstrap scripts;
- development-container integration;
- IDE extension.

---

## 10.5 Organization Overview

Recommended metrics:

```text
Current month

Active developers
Repositories monitored
Observed AI tokens
Estimated AI spend
Exact-data coverage
Validation coverage
Unattributed usage
Usage anomalies
Agent health
```

Filters:

- organization;
- team;
- repository;
- project;
- provider;
- model;
- language;
- work category;
- date range.

---

## 10.6 Cross-Provider Monitoring

Planned providers:

- Claude Code;
- OpenAI Codex;
- OpenCode;
- Cursor;
- GitHub Copilot;
- internal agents;
- API-based engineering tools.

Each provider should show:

- coverage;
- accuracy;
- parser status;
- available fields;
- known limitations.

---

## 10.7 Cost Governance

Features:

- organization budgets;
- team budgets;
- repository budgets;
- provider budgets;
- model budgets;
- budget thresholds;
- forecasted month-end spend;
- anomaly detection;
- cost allocation;
- usage trends;
- inactive license detection when data is available.

Cost confidence:

```text
Provider billed cost
Exact tokens with official pricing
Estimated tokens with configured pricing
Unknown
```

---

## 10.8 Workflow and Validation Monitoring

Organization-level metrics:

- AI-assisted work with validation;
- first-validation pass rate;
- median rework cycles;
- unvalidated merged changes;
- reverted AI-associated changes;
- work units without commits;
- validation by team and repository;
- CI failures after AI-associated changes;
- unattributed AI usage.

These should be described as workflow and observability metrics, not employee-productivity scores.

---

## 10.9 Policy Engine

Example policies:

```text
Only approved providers may be used.
Prompt text must not be uploaded.
Selected repositories must use local-only mode.
Validation is required before work is considered completed.
File paths may be retained for only 30 days.
Selected models may not be used for sensitive repositories.
```

Policy states:

- Compliant
- Warning
- Violation
- Unknown due to insufficient evidence

---

## 10.10 Alerts

Alert channels:

- email;
- Slack;
- Microsoft Teams;
- webhook;
- SIEM later.

Example alerts:

- budget reached 80%;
- unusual usage spike;
- provider parser stopped;
- unapproved model used;
- high-token unvalidated activity;
- usage is mostly estimated;
- inactive agent;
- unusually high unattributed usage;
- repository monitoring disabled;
- privacy-policy violation.

Alerts should be configurable and summarized to avoid notification fatigue.

---

## 10.11 Reports

### Weekly Engineering AI Report

- usage by team and provider;
- cost changes;
- validation coverage;
- rework hotspots;
- provider-health issues;
- notable anomalies;
- recommended actions.

### Monthly Executive Report

- total AI engineering spend;
- adoption;
- repository coverage;
- validated activity;
- cost trends;
- risks;
- policy compliance.

### Technical Coverage Report

- parser health;
- exact versus estimated data;
- attribution quality;
- integration failures;
- unmonitored repositories;
- inactive agents.

---

# 11. Privacy and Security Model

## 11.1 Default Cloud Payload

Allowed by default:

- organization identifier;
- project and repository identifier;
- provider;
- model;
- token totals;
- timestamps;
- aggregated file-change counts;
- validation status;
- commit and pull-request identifiers;
- work-unit category;
- attribution confidence;
- estimated cost.

Not uploaded by default:

- full prompts;
- source code;
- patch contents;
- full command output;
- environment variables;
- secrets;
- unrestricted local paths.

---

## 11.2 Privacy Modes

### Strict Metadata Mode

- no prompts;
- no source;
- no patches;
- no full paths;
- only aggregated metadata.

### Redacted Context Mode

- local prompt summary;
- redacted filenames;
- work category;
- limited diagnostic metadata.

### Organization-Controlled Mode

- custom policies;
- suitable for private cloud or self-hosted environments;
- explicit developer disclosure.

---

## 11.3 Developer Transparency

Every developer should be able to inspect:

- what is collected;
- what remains local;
- what is uploaded;
- which organization policies apply;
- retention duration;
- recent synchronization activity.

---

# 12. Organization Roles and Permissions

## Organization Owner

- billing;
- organization settings;
- privacy policy;
- all teams;
- integrations;
- retention.

## Organization Admin

- teams;
- users;
- agents;
- repositories;
- policies;
- reports.

## Engineering Leader

- assigned teams;
- team analytics;
- project analytics;
- reports;
- alerts.

## Security or Governance

- policy violations;
- provider usage;
- audit logs;
- retention;
- exports.

## Team Member

- personal analytics;
- own privacy status;
- permitted team-level aggregates;
- own work-unit corrections.

## Auditor

- read-only compliance reports;
- audit logs;
- approved exports.

---

# 13. Integrations Roadmap

## First Priority

### GitHub

Use for:

- organizations;
- teams;
- repositories;
- branches;
- commits;
- pull requests;
- reviews;
- issue references;
- CI checks.

### Slack

Use for:

- weekly reports;
- budget alerts;
- provider-health alerts;
- policy warnings.

### Jira or Linear

Use for:

- issue titles;
- task categories;
- project association;
- work-unit grouping;
- outcome signals.

## Second Priority

- GitLab;
- Microsoft Teams;
- Sentry;
- Datadog;
- OpenTelemetry;
- Okta;
- Microsoft Entra ID.

## Enterprise Priority

- SCIM;
- SIEM;
- data warehouse export;
- private-cloud deployment;
- self-hosted deployment.

---

# 14. Business Model

Pricing below is a starting hypothesis and should be validated with pilot customers.

## 14.1 TokenOps Local

**Free forever**

Include:

- local tracking;
- unlimited local history;
- multiple projects;
- automatic work units;
- personal insights;
- model comparisons;
- local exports;
- privacy controls;
- no account required.

The local collector may be open source to improve adoption and trust.

---

## 14.2 TokenOps Team

Possible pricing:

```text
$99/month including 10 active developers
$8–10 per additional active developer
```

Include:

- organization dashboard;
- GitHub integration;
- team reporting;
- cost monitoring;
- budgets;
- alerts;
- 90-day history;
- basic RBAC.

---

## 14.3 TokenOps Business

Possible pricing:

```text
$12–20 per active developer/month
Minimum monthly commitment
```

Add:

- SSO;
- advanced RBAC;
- Jira and Linear;
- longer retention;
- custom policies;
- audit logs;
- API access;
- scheduled reports;
- multiple workspaces.

---

## 14.4 TokenOps Enterprise

Annual contract.

Include:

- SCIM;
- private-cloud or self-hosted deployment;
- data residency;
- custom retention;
- SIEM;
- dedicated support;
- SLA;
- security reviews;
- custom contracts;
- volume pricing.

---

# 15. Target Customer

Initial target:

- 20–200 developers;
- meaningful AI coding-tool usage;
- more than one AI provider;
- GitHub-based workflow;
- limited cross-tool visibility;
- an engineering-platform, DevOps, FinOps, or governance function;
- concern about spend, validation, or policy.

Likely buyers:

- CTO;
- VP of Engineering;
- Head of Engineering;
- Platform Engineering Lead;
- Engineering Operations Lead;
- FinOps Lead;
- AI Governance Lead.

The developer is the user. The engineering leader is the buyer.

---

# 16. Pilot Strategy

Offer a 30-day paid or low-cost pilot for 10–30 developers.

## Pilot Setup

- connect GitHub;
- install local agents;
- select privacy mode;
- configure validation commands;
- create teams;
- configure pricing assumptions;
- select repositories.

## Pilot Deliverable

```text
AI Engineering Observability Report

- Usage by provider, model, team, and repository
- Exact versus estimated coverage
- Spend allocation
- Validation coverage
- High-rework work units
- High-token unvalidated activity
- Unattributed usage
- Provider and parser health
- Policy risks
- Recommended improvements
```

## Pilot Promise

> TokenOps will show where AI engineering usage is going, how much is connected to observable development activity, and where the largest cost, validation, and visibility gaps exist.

Do not promise a fixed productivity increase until customer evidence supports it.

---

# 17. Development Roadmap

## Stage A — Accuracy Foundation

**Current status (2026-07-30): substantially complete for Local v2.**
Project isolation, provenance, parser health, unknown attribution, budget
correction, terminology, and local privacy controls are implemented. Validation
is bound to the latest project/session/snapshot/commit context, while stronger
file-level invalidation remains open.

### Build

- project IDs;
- multi-project support;
- raw event store;
- parser versions;
- exact versus estimated usage;
- no fallback attribution;
- validation association;
- corrected budgets;
- terminology updates;
- privacy controls.

### Exit Criteria

- no project-data mixing;
- every token total has a source;
- unmatched changes remain unattributed;
- validation points to specific work;
- parser health is visible.

---

## Stage B — Solo Developer Experience

**Current status (2026-07-30): substantially complete.** Guided setup,
provider/repository detection, validation suggestions, the evidence-first
overview, activity timeline, data-quality indicators, and provider health are
working. CLI project switching works; interactive dashboard switching and an
upload/import-date browser remain next.

### Build

- guided setup;
- provider auto-detection;
- repository auto-detection;
- validation suggestions;
- redesigned overview;
- activity timeline;
- project switching;
- data-quality indicators;
- provider health.

### Exit Criteria

A new user can install TokenOps and see useful information in under ten minutes.

---

## Stage C — Automatic Work Units

**Current status (2026-07-30): partially complete.** The schema, grouping
engine, automatic names, confidence, branch context, and field corrections are
working. Commit boundaries are not automatically claimed without evidence.
Manual merge/split, boundary editing, and a dedicated detail experience remain.

### Build

- grouping engine;
- work-unit schema;
- Git branch and commit boundaries;
- automatic naming;
- confidence explanations;
- merge and split corrections;
- work-unit detail view.

### Exit Criteria

Most meaningful AI-assisted activity is grouped without manual input.

---

## Stage D — Actionable Insights

**Current status (2026-07-30): initial implementation.** Evidence-backed rules
cover repeated connected context, high-token/no-change activity, broad scope,
and missing validation. Rework cycles, stale context, richer work splitting,
controlled model comparison, and weekly reports remain.

### Build

- repeated-context detection;
- high-token low-activity detection;
- rework cycles;
- stale-context detection;
- work-splitting suggestions;
- fair model comparisons;
- weekly personal report.

### Exit Criteria

Every insight contains evidence and a concrete recommended action.

---

## Stage E — Organization Alpha

**Current status (2026-07-30): not started.** This stage requires a deployed,
tenant-isolated backend and design-partner validation; it is not represented by
placeholder local screens.

### Build

- cloud ingestion;
- organizations and teams;
- agent enrollment;
- GitHub integration;
- team usage;
- cost dashboard;
- privacy policies;
- basic RBAC;
- basic alerts.

### Exit Criteria

Three to five design-partner organizations use TokenOps for several weeks.

---

## Stage F — Organization Beta

**Current status (2026-07-30): not started.**

### Build

- billing;
- budgets;
- Slack alerts;
- Jira or Linear;
- scheduled reports;
- policy engine;
- audit logs;
- agent management;
- retention controls;
- customer onboarding.

### Exit Criteria

Organizations can onboard without direct engineering intervention.

---

## Stage G — Enterprise Readiness

**Current status (2026-07-30): not started.**

### Build

- SSO;
- SCIM;
- SIEM;
- self-hosted deployment;
- private-cloud deployment;
- data residency;
- advanced permissions;
- security documentation;
- backup and recovery;
- SLA monitoring.

---

## Suggested Solo-Developer Timeline

### First 30 Days

1. Add project-aware database migration.
2. Add raw event storage.
3. Add parser versions and provider diagnostics.
4. Remove fallback attribution.
5. Separate exact and estimated usage.
6. Correct budget calculations.
7. Rename misleading metrics.

### Days 31–60

1. Bind validation to snapshots and commits.
2. Capture more command and patch events.
3. Redesign the activity timeline.
4. Add evidence and attribution explanations.
5. Add local privacy and retention controls.
6. Improve onboarding.

### Days 61–90

1. Build automatic work-unit grouping.
2. Add Git branch and commit boundaries.
3. Generate automatic titles.
4. Add merge and split correction controls.
5. Add first rework and context insights.
6. Release TokenOps Local v2.

### Months 4–6

1. Add Tree-sitter support.
2. Add GitHub integration.
3. Add pull-request and CI association.
4. Improve model comparisons.
5. Add weekly personal reports.
6. Recruit organization design partners.

### Months 7–9

1. Build cloud organization backend.
2. Add team and repository dashboards.
3. Add agent enrollment.
4. Add redacted metadata synchronization.
5. Add budgets and alerts.
6. Begin paid pilots.

---

# 18. Success Metrics

## 18.1 Solo Product

Track:

- installation completion;
- time to first useful dashboard;
- weekly active developers;
- four-week retention;
- monitored projects per user;
- exact-token coverage;
- attribution coverage;
- validated work-unit coverage;
- insight interaction;
- correction frequency;
- export usage.

## 18.2 Organization Product

Track:

- active monitored developers;
- connected repositories;
- captured AI usage percentage;
- exact-data coverage;
- validation coverage;
- unattributed usage;
- alert usefulness;
- report engagement;
- pilot-to-paid conversion;
- retention;
- expansion in monitored developers;
- agent-health rate.

Raw token consumption should not be treated as a success metric.

---

# 19. What Not to Build Yet

Avoid until the evidence foundation is strong:

- developer productivity leaderboards;
- universal productivity scores;
- public token rankings;
- badges based on weak heuristics;
- graph visualizations without clear user value;
- untraceable AI-generated recommendations;
- too many provider integrations at once;
- Cognee-based memory without a concrete workflow;
- Kubernetes-heavy infrastructure;
- full self-hosting before customer demand;
- automated employee performance reports;
- complex model recommendations with insufficient samples.

---

# 20. Final Positioning

## Product Category

**AI Engineering Observability**

## Solo Headline

> See where your coding-agent tokens go and what happens after you use them.

## Organization Headline

> Understand and govern how your engineering organization uses AI.

## Full Product Description

> TokenOps connects AI coding usage with repositories, changes, validation, commits, pull requests, cost, and rework. Developers receive a free local observability dashboard, while organizations receive centralized visibility, budgets, policies, alerts, and workflow analytics across AI providers.

## Core Business Separation

```text
Free product:
Help developers understand their own AI-assisted workflow.

Paid product:
Help organizations understand and govern AI engineering systems.
```

## Most Important Strategic Decision

Do not build the organization platform on top of unreliable composite scores.

First make the local evidence trail accurate and inspectable. The local agent becomes the data foundation, the free product becomes the distribution channel, and the organization control plane becomes the commercial offering.
