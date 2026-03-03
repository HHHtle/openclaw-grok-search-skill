---
name: grok-search
description: OpenClaw-native Grok web search and fetch via OpenAI-compatible API. Use when you need real-time web search results, structured JSON summaries, or full-page Markdown fetch with a custom Grok/OpenAI base URL and API key.
---

# Grok Search (OpenClaw)

## Overview
Use a local script to call a Grok/OpenAI-compatible endpoint for:
- Web search with JSON results
- Web page fetch with structured Markdown
- Optional config test

## Setup

Set API key + base URL using OpenClaw config or env vars.

OpenClaw config (recommended):
```bash
clawdbot config set skills.entries.grok-search.apiKey "YOUR-KEY"
clawdbot config set skills.entries.grok-search.config.baseUrl "https://your-api-endpoint/v1"
clawdbot config set skills.entries.grok-search.config.model "grok-4-fast"
```

Env vars (override config):
```bash
export GROK_API_KEY="YOUR-KEY"
export GROK_API_URL="https://your-api-endpoint/v1"
export GROK_SEARCH_MODEL="grok-4-fast"
```

## Commands

Search:
```bash
python3 {baseDir}/scripts/grok_search.py search "AI video editing"
python3 {baseDir}/scripts/grok_search.py search --platform "GitHub,Reddit" --min-results 5 --max-results 8 "MCP grok search"
python3 {baseDir}/scripts/grok_search.py search --json "OpenClaw skills"
```

Fetch:
```bash
python3 {baseDir}/scripts/grok_search.py fetch "https://example.com"
```

Config check:
```bash
python3 {baseDir}/scripts/grok_search.py config
python3 {baseDir}/scripts/grok_search.py config --test
```

## Output

- `search` returns JSON array with `title`, `url`, `description` (or formatted text by default)
- `fetch` returns full-page structured Markdown
- `config` returns masked key + connectivity info

## Notes

- Uses `POST /chat/completions` on the configured base URL.
- Adds local time context when query includes time-related keywords.
