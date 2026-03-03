# OpenClaw Grok Search Skill

OpenClaw-native Grok web search + fetch using an OpenAI-compatible API endpoint.

## Features
- Web search with structured JSON results
- Full-page fetch into Markdown
- Config test command
- Custom base URL + API key from OpenClaw config or environment variables

## Setup

Use OpenClaw config (recommended):
```bash
clawdbot config set skills.entries.grok-search.apiKey "YOUR-KEY"
clawdbot config set skills.entries.grok-search.config.baseUrl "https://your-api-endpoint/v1"
clawdbot config set skills.entries.grok-search.config.model "grok-4.1-fast"
```

Environment variables (override config):
```bash
export GROK_API_KEY="YOUR-KEY"
export GROK_API_URL="https://your-api-endpoint/v1"
export GROK_SEARCH_MODEL="grok-4.1-fast"
```

## Usage

Search:
```bash
python3 scripts/grok_search.py search "AI video editing"
python3 scripts/grok_search.py search --platform "GitHub,Reddit" --min-results 5 --max-results 8 "MCP grok search"
python3 scripts/grok_search.py search --json "OpenClaw skills"
```

Fetch:
```bash
python3 scripts/grok_search.py fetch "https://example.com"
```

Config check:
```bash
python3 scripts/grok_search.py config
python3 scripts/grok_search.py config --test
```

## Notes
- Uses `POST /chat/completions` on the configured base URL.
- Adds local time context when query includes time-related keywords.

## License
MIT
