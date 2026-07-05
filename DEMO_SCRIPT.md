# TokenOps Demo Script

## 30-Second Pitch

TokenOps is a local-first observability dashboard for AI coding work. It reads Codex, Claude, and OpenCode logs, connects token spend to code graph evidence, records quality checks, and tells you how healthy the AI-assisted workflow looks without uploading raw prompts or source code.

The core intelligence layer is powered by Cognee. Cognee gives TokenOps a code graph, which lets the app move beyond raw token counting and ask whether AI work produced inspectable code structure.

It does not claim that more code means better work. It separates token usage, graph-backed output evidence, quality validation, reviewability, rework, and confidence.

## Demo Flow

### 1. Start With The Problem

"AI coding is now part of daily development, but teams usually cannot answer basic questions: which models are consuming tokens, which projects are using them, whether the work produced validated code, and where the workflow is wasteful."

### 2. Show Local-First Setup

Run:

```bash
tokenops doctor
tokenops cognee
```

Say:

"TokenOps reads local provider logs and local repo structure. Cognee is active as the code intelligence layer, and Cognee Cloud is configured for future graph publishing."

### 3. Show The Dashboard Overview

Open:

```bash
tokenops dashboard
```

Point to:

- AI Work Evidence: risk-adjusted graph output per token.
- Validated Estimate: broader estimate using quality and maintainability.
- Evidence Tokens: tokens tied to scored graph evidence.
- Score Coverage: how much of the observed work has enough evidence.

Say:

"Low confidence is not failure. It is honesty. If most sessions do not have graph-backed evidence, TokenOps says so."

### 4. Show Workflow Quality

Point to Workflow Quality.

Say:

"This is the main product insight. It tracks evidence coverage, validated work, rework control, workflow focus, reviewability, and token signal. It is not rewarding big code. It is asking whether the AI-assisted workflow is inspectable and healthy."

### 5. Show Cognee Intelligence Layer

Say:

"This is the sponsor integration and it is central to the product. Cognee turns the codebase into a graph of files, functions, classes, interfaces, and endpoints. TokenOps compares Cognee-backed graph snapshots before and after AI coding work, then uses that as evidence. Without Cognee-style code intelligence, this would just be token accounting. With Cognee, it becomes workflow observability."

### 6. Show Graph Evidence

Point to Graph Evidence.

Say:

"This replaces the old abstract graph map. It now shows what the graph is useful for: current graph size, changed evidence, node-type breakdown, and recent evidence rows."

Add:

"This is why Cognee is useful here: it gives us a structured representation of the codebase that can be measured, compared, and eventually published or recalled through Cognee Cloud."

### 7. Show Usage And Model Tracking

Point to Plan Status, Token Split, Model Evidence, Folder Tokens.

Say:

"TokenOps answers operational questions: which model is used, where tokens are spent, how close Codex is to its local rate-limit window, and which project folders consume tokens."

### 8. Close With Accuracy

Use this exact line:

"TokenOps is not an anti-cheat system and not a performance-review tool. It is an evidence dashboard. It makes AI coding usage observable, flags weak confidence, and helps teams improve workflow quality."

## Two-Minute Judge Script

TokenOps is a local-first AI coding observability product. It reads local Codex, Claude, and OpenCode logs, watches the repository structure, records quality checks, and produces a dashboard for AI-assisted development.

The key idea is that token usage alone is useless. More code is not automatically better either. So TokenOps separates the signals:

- token usage by model, provider, day, month, and folder
- graph-backed output evidence from Cognee and the local AST fallback
- quality evidence from tests and checks
- workflow quality from rework, coverage, focus, and reviewability
- confidence, so weak data is clearly labeled

Cognee is the intelligence layer and the most important technical enabler. It represents the repo as a code graph, which lets TokenOps compare before and after snapshots. That graph evidence is used to ask whether an AI session produced meaningful structural change, but the final analysis is risk-adjusted. Large changes get diminishing returns, broad diffs get reviewability penalties, and missing evidence lowers confidence.

The sponsor fit is direct: Cognee turns unstructured source code into graph-backed knowledge, and TokenOps uses that knowledge to make AI coding measurable, inspectable, and eventually shareable through Cognee Cloud.

The product is useful because it gives developers and teams a practical way to understand AI coding behavior: which models are worth using, where tokens are going, which sessions produced validated work, and where the workflow needs improvement.

The important honesty is that TokenOps does not prove developer productivity. It gives an auditable local evidence layer for AI coding work.
