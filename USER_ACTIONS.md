# Things I Need From You

This file is for setup items that need your account, keys, or product decisions.

## Gemini Suggestions

- Done: local `.env` support exists.
- Done from you: Gemini API key has been added to `.env`.
- Optional: export it instead of using `.env` before running the dashboard:

```bash
export GEMINI_API_KEY="your-key-here"
```

TokenOps also accepts `GOOGLE_API_KEY`.

## Optional Gemini Model Override

TokenOps defaults to `gemini-3.5-flash` for cheap dashboard insights.

Override it if needed:

```bash
export TOKENOPS_GEMINI_MODEL="gemini-3.5-flash"
```

## Privacy Decision

Current behavior is conservative:

- Gemini receives summary metrics, score history, token counts, file counts, and file extensions.
- Gemini does not receive raw prompts, source code, or full file paths.
- If no API key is present, TokenOps uses local rule-based suggestions.

Optional prompt-level intent extraction is now available, but only when explicitly enabled:

```bash
export TOKENOPS_GEMINI_INTENTS=1
```

With that flag enabled, TokenOps may send raw prompt text to Gemini to classify action, target, scope, and task type during ingest/resync. It still excludes source code and full file paths.

## GitHub Identity

Local identity is implemented.

Unverified local profile:

```bash
tokenops login github --username yourname
```

Normal browser login:

```bash
tokenops login github --client-id your-github-oauth-client-id
tokenops login github
```

The client id is saved locally and is not a secret. After that first setup, `tokenops login github` opens the browser and completes GitHub device login.

Verified token shortcut:

```bash
tokenops login github --token "$GITHUB_TOKEN"
```

TokenOps stores public identity metadata in `~/.tokenops/identity.json` and the OAuth client id in `~/.tokenops/auth.json`; it does not store GitHub tokens.

## Later Decisions

- Done: public profile identity starts with GitHub login.
- Confirm whether hosted profiles are needed or if static exports are enough for v1.
- Keep testing real Codex sessions so command, patch, and future tool-event formats stay covered.
- Keep testing real OpenCode sessions; turn-level token and file attribution still need more schema coverage.
- Done: Cognee 1.2.2 was installed in `.venv` and the forced Cognee backend returned TokenOps nodes. Next Cognee decision is whether to use an API key for Cognee's LLM-backed graph extraction path.
