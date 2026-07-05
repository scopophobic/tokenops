# <APP_NAME> — Hackathon Build Plan
**Solo. 5 Days. Ship it.**

---

## The Problem

AI coding tools are everywhere but nobody knows if they're actually using them well. Organizations are wasting tokens with no visibility into efficiency. Freshers have no way to prove they can code with AI effectively — there's no portfolio, no credential, no proof of work.

Token counters like ccusage already exist. They tell you *what you spent*. Nobody tells you *what you got for it.*

---

## What You're Building

A local-first developer tool that:
1. Reads AI coding session data from existing coding harness log files (no new tool to learn)
2. Parses your codebase into a structural knowledge graph via Cognee's AST engine
3. Calculates a real efficiency score — tokens vs actual architectural output
4. Teaches better prompting via Cognee-powered pattern analysis
5. Shows everything on a rich personal dashboard
6. Generates a public GitHub-style profile page to share efficiency as proof of work

**Deployed as:** `pip install <app_name>` → runs locally → dashboard at `localhost:3000` → public profile at `<app_name>.sh/u/yourname`

---

## Core Formula

```
Efficiency Score = (Δ Weighted Architectural Nodes / Total Tokens) × (1 / 1 + Semantic Churn)
```

### Components

**Δ Weighted Architectural Nodes**
Structural changes detected in Cognee's AST graph after each session.

```python
NODE_WEIGHTS = {
    'function': 1,
    'class': 3,
    'module': 2,
    'api_endpoint': 2,
    'interface': 2,
}
weighted_delta = sum(NODE_WEIGHTS.get(node.type, 1) for node in new_nodes)
```

**Total Tokens**
Input + output tokens parsed from coding harness JSONL log files.

**Semantic Churn**
Consecutive prompts touching the same AST node scope before moving on.
- Same scope = same file + same function/class node in Cognee's graph
- High churn = spinning wheels = penalised score

---

## Architecture

```
┌──────────────────────────────────────────────────────┐
│                  User's Machine (Local)              │
│                                                      │
│   Coding Harness (Claude Code, Codex, Gemini CLI...) │
│              ↓ writes JSONL log files                │
│                                                      │
│  ┌────────────────────────────────────────────────┐  │
│  │           <APP_NAME> Background Process        │  │
│  │                                                │  │
│  │  1. File Watcher (ccusage-inspired approach)   │  │
│  │     reads ~/.claude/projects/...               │  │
│  │     reads ~/.codex/... etc.                    │  │
│  │                                                │  │
│  │  2. Token Parser                               │  │
│  │     extracts: prompt, tokens, timestamp,       │  │
│  │     session ID, file context                   │  │
│  │     fallback: tiktoken for count               │  │
│  │                                                │  │
│  │  3. Intent Extractor                           │  │
│  │     Gemini Flash call → structured output      │  │
│  │     {action, target, scope}                    │  │
│  │                                                │  │
│  │  4. Cognee AST Engine                          │  │
│  │     cognee.codify() on workspace               │  │
│  │     before → after snapshot diff               │  │
│  │     detects new/modified nodes + types         │  │
│  │                                                │  │
│  │  5. Efficiency Scorer                          │  │
│  │     applies formula + weights                  │  │
│  │     detects churn                              │  │
│  │     normalises to 0–100                        │  │
│  │                                                │  │
│  │  6. Cognee Memory Layer                        │  │
│  │     ingests prompt history                     │  │
│  │     builds pattern knowledge graph             │  │
│  │     generates prompting suggestions            │  │
│  └────────────────────────────────────────────────┘  │
│                       ↓                              │
│         Local SQLite / LanceDB (Cognee default)      │
│                       ↓                              │
│      Dashboard (FastAPI + React) localhost:3000       │
│                       ↓                              │
│         Optional: sync metadata to public profile    │
│              <app_name>.sh/u/yourname                │
└──────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer | Tool | Why |
|---|---|---|
| Log parsing | Python + custom parser | ccusage-inspired, own the code |
| Token fallback | `tiktoken` | Accurate, fully offline |
| AST + knowledge graph | `cognee` | Core differentiator |
| Intent extraction | Gemini Flash API | Cheap, fast, good fit for dashboard-scale coaching |
| Local DB | LanceDB (Cognee default) | Zero config |
| Backend | FastAPI | Lightweight, fast to build |
| Dashboard | React + Recharts | Charts out of the box |
| Public profile | Static page generation | No infra needed for v1 |
| Distribution | PyPI (`pip install`) | One command, zero friction |

---

## Feature List (Prioritised)

| Priority | Feature | Risk |
|---|---|---|
| P0 | Token data collection (ccusage approach) | Low |
| P0 | Cognee AST integration + efficiency formula | High |
| P0 | Personal dashboard — core metrics | Low |
| P1 | Prompting suggestions via Cognee memory | Medium |
| P1 | Activity heatmap + trend charts | Low |
| P1 | Domain breakdown (what kind of code you ship) | Low |
| P2 | Badge system | Low |
| P2 | Public GitHub-style profile page | Low |
| P3 | Org/team view | — (pitch only, roadmap slide) |

If Day 3 goes badly, P0 alone is a shippable product. P1 makes it great. P2 makes it memorable.

---

## Dashboard Design

### Personal Dashboard (`localhost:3000`)

```
┌─────────────────────────────────────────────────────────┐
│  <APP_NAME> — @username                                 │
│                                                         │
│  Efficiency Score: 84        ↑12% this week             │
│  [Activity heatmap — 12 weeks of sessions]              │
│                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐ │
│  │ Tokens Used  │  │  Avg Churn   │  │ Nodes Shipped │ │
│  │  124k total  │  │  1.8 / task  │  │  47 this mo   │ │
│  └──────────────┘  └──────────────┘  └───────────────┘ │
│                                                         │
│  Token Efficiency Over Time        [line chart]         │
│                                                         │
│  Domain Breakdown                  [bar chart]          │
│  Auth      ████████ 34%                                 │
│  API        ██████  28%                                 │
│  UI           ████  18%                                 │
│  Database      ███  12%                                 │
│  Other          ██   8%                                 │
│                                                         │
│  Prompting Insights (powered by Cognee)                 │
│  ⚠  You churn 3x more on frontend tasks                │
│  ✓  Your API prompts are first-shot 71% of the time    │
│  💡 Include file context — saves avg 2 correction rounds│
│                                                         │
│  Badges                                                 │
│  🏆 Architect    ⚡ First-shot    📈 Improving          │
│                                                         │
│  [Share Profile →]                                      │
└─────────────────────────────────────────────────────────┘
```

### Public Profile (`<app_name>.sh/u/yourname`)

```
┌─────────────────────────────────────────────────────────┐
│  @yourname — AI Coding Efficiency Profile               │
│                                                         │
│  Efficiency Score: 84   Top 15% of users               │
│                                                         │
│  [Activity heatmap — contribution graph style]          │
│                                                         │
│  Domain Expertise                                       │
│  ◉ API Design    ◉ Auth Systems    ○ Frontend           │
│                                                         │
│  Prompting Style                                        │
│  First-shot rate: 71%   Avg churn: 1.8                 │
│  Avg tokens per feature: 2,400                         │
│                                                         │
│  Trend: ↑ Improving (last 4 weeks)                     │
│                                                         │
│  Badges                                                 │
│  🏆 Architect    ⚡ First-shot    📈 Improving          │
│                                                         │
│  Verified by <APP_NAME> — local data, user controlled  │
└─────────────────────────────────────────────────────────┘
```

**Note:** Public profile only shares metadata — scores, domains, badges. Never raw prompts or code. User explicitly opts in and controls what's visible.

---

## Badge System

| Badge | Criteria |
|---|---|
| 🏆 Architect | Shipped 10+ class/module nodes |
| ⚡ First-shot | >60% of sessions resolved in 1-2 prompts |
| 📈 Improving | Efficiency score up 3 weeks in a row |
| 🎯 Precise | Avg tokens per node under threshold |
| 🔁 Persistent | Active sessions 5+ days in a row |
| 🧠 Deep Thinker | High complexity nodes (weighted delta >10 in a session) |

---

## Day-by-Day Plan

### Day 1 — Data Collection Layer
**Goal: Raw token data flowing in by end of day**

- [ ] Study ccusage source — understand JSONL log structure for Claude Code
- [ ] Write Python file watcher monitoring `~/.claude/projects/`
- [ ] Parse JSONL → extract prompt, tokens (input/output), timestamp, session ID, file context
- [ ] Add tiktoken as fallback if log doesn't include token counts
- [ ] Store raw sessions in local SQLite
- [ ] Test: run Claude Code, make real prompts, verify parser catches them

**End of day check:** Can you print a live feed of "Session X · Y tokens · prompt: Z"? ✓

---

### Day 2 — Cognee AST Integration
**Goal: Codebase in knowledge graph, delta detection working**

- [ ] `pip install cognee` — run quickstart, understand actual output of `cognee.codify()`
- [ ] Write `snapshot_codebase(path)` — runs codify, stores graph state with timestamp
- [ ] Write `compute_delta(before, after)` — returns list of new/modified nodes with types
- [ ] Apply node weights → `weighted_delta` value
- [ ] Wire to Day 1: new session detected → snapshot before → session ends → snapshot after → compute delta

**⚠ Critical:** Test `cognee.codify()` on a real project first thing Day 2 morning. If it's slow or the output isn't what you expect, you have time to adapt. Discovering this on Day 4 kills the project.

**End of day check:** Add a function via Claude Code. Does your system detect +1 function node? ✓

---

### Day 3 — Efficiency Scoring + Intent Parser
**Goal: Formula producing real, meaningful scores**

- [ ] Intent extractor: Gemini Flash call with structured output prompt
  ```
  Given this developer prompt, extract:
  { "action": "add|fix|refactor|explain", "target": "function or concept name", "scope": "file or module name" }
  Return JSON only.
  ```
- [ ] Churn detector: group consecutive prompts by scope, count repeats on same AST node scope
- [ ] Implement full efficiency formula
- [ ] Normalise scores 0–100 for dashboard readability
- [ ] Store score + all components per session in SQLite

**End of day check:** Does a clean session (few tokens, new function, no churn) score higher than a messy one (many tokens, no structural change, lots of back-and-forth)? Sanity check manually. ✓

---

### Day 4 — Cognee Intelligence + Dashboard
**Goal: Suggestions working, dashboard showing real data**

**Morning — Cognee memory layer:**
- [ ] `cognee.add()` prompt history into memory dataset
- [ ] Query Cognee for patterns across sessions
- [ ] Generate 2–3 actionable, specific suggestions per user
- [ ] Domain breakdown: classify node types + intent targets into domain buckets

**Afternoon — Dashboard:**
- [ ] FastAPI backend: `/scores`, `/sessions`, `/suggestions`, `/domains`, `/badges` endpoints
- [ ] React frontend:
  - Efficiency score + weekly trend
  - Activity heatmap (12 weeks)
  - Token efficiency line chart
  - Domain breakdown bar chart
  - Prompting insights panel (Cognee suggestions)
  - Badge display
- [ ] Badge computation logic

**End of day check:** Open dashboard, see real scores from your last 2 days of testing. ✓

---

### Day 5 — Public Profile + Polish + Demo Prep
**Goal: Shipped, shareable, demo-ready**

- [ ] Public profile static page generator
  - Opt-in export: user runs `<app_name> export-profile`
  - Generates shareable metadata JSON (no raw prompts/code)
  - Hosted profile page at `<app_name>.sh/u/yourname` OR self-hostable static HTML
- [ ] Fix top 3 bugs from Day 4
- [ ] Seed with realistic demo data as fallback if live demo breaks
- [ ] Publish to PyPI: `pip install <app_name>`
- [ ] Write README with install + quickstart

**Demo script (5 min):**
1. The problem — show token waste, no measurement, no fresher proof of work (60 sec)
2. `pip install <app_name>` — zero friction setup (30 sec)
3. Live: make some Claude Code prompts, show dashboard updating in real time (90 sec)
4. Show efficiency score with explanation — good vs bad session comparison (60 sec)
5. Show Cognee suggestion — specific, actionable, derived from their actual patterns (30 sec)
6. Show public profile — "this is your AI coding CV" (30 sec)
7. Roadmap slide — org view, multi-harness, team leaderboards (30 sec)

---

## Pitch Angles

**"How is this different from ccusage?"**
ccusage counts tokens. We measure efficiency — tokens relative to structural code output. Completely different insight. ccusage tells you what you spent. We tell you what you got for it and how to spend less next time.

**"Why Cognee?"**
AST parsing into a knowledge graph lets us measure structural code change, not just text diff. The memory layer lets us learn your prompting patterns over time. Running an LLM to re-read your entire codebase after every prompt would cost 100x more. Cognee does it locally, structurally, for near zero cost.

**"Why local-first?"**
Your prompts contain internal architecture, business logic, sensitive code. Nothing leaves your machine without explicit opt-in. This isn't a limitation — it's the feature. Enterprise will never adopt a tool that ships prompts to a third-party cloud.

**"What about org view?"**
On the roadmap. The data model supports it today — efficiency scores and session metadata are already structured for aggregation. We're building the individual layer first because trust has to start there.

---

## Biggest Risks

| Risk | Mitigation |
|---|---|
| `cognee.codify()` slow on large repos | Test Day 2 morning, scope demo to small workspace |
| Log format changes between Claude Code versions | Pin to tested version, document assumption |
| Churn detection is imprecise | Frame as "v1 heuristic, improves with more data" |
| Public profile hosting needs infra | v1 = self-hostable static HTML export, no server needed |
| PyPI publish fails last minute | Test publish to TestPyPI on Day 4 |

---

## What Success Looks Like

Someone installs your tool with one command. They use Claude Code for an hour. They open the dashboard and see exactly where they wasted tokens and why. They get a Cognee suggestion that's specific to their actual behaviour. They share their profile link in their next job application.

That's the product. Ship that.
