# hermes-monid-websearch

> Hermes Agent plugin for Monid/TinyFish — web search & fetch via Monid's agent infrastructure.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![npm version](https://img.shields.io/npm/v/hermes-monid-websearch.svg)](https://www.npmjs.com/package/hermes-monid-websearch)
[![GitHub stars](https://img.shields.io/github/stars/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/issues)
[![CI](https://github.com/0xrumha/hermes-monid-websearch/actions/workflows/ci.yml/badge.svg)](https://github.com/0xrumha/hermes-monid-websearch/actions/workflows/ci.yml)

> [Bahasa Indonesia](README_ID.md) | [中文](README_ZH.md)

## What is this?

A [Hermes Agent](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) plugin that routes `web_search` and `web_extract` tool calls through [Monid](https://monid.ai/docs/api/overview)'s API, powered by [TinyFish](https://monid.ai/blog/tinyfish).

The official TinyFish docs currently advertise search and fetch as free ($0/call). This plugin has **no runtime price guard** and no public quota/SLA guarantees were established at the time of writing. Verify TinyFish pricing and terms before production use.

## Why use this?

| Provider | Search cost | Extract cost |
|----------|-------------|--------------|
| SerpAPI | $25/1K calls | — |
| Tavily | $8/1K calls | $0.008/credit |
| Exa | $7/1K calls | $1/1K pages |
| Brave | $5/1K calls | — |
| **TinyFish (this plugin)** | **currently $0** | **currently $0** |

- **Web search** — structured web results with titles, URLs, and snippets
- **Web fetch** — fetch pages, render JavaScript-heavy pages when needed, and return clean extracted content in the requested format
- **Fetch caching** — control cache via `fetch_ttl` (omit for TinyFish default, 0 for live fetch)

## Installation

### 1. Get a Monid API key

1. Create an account at [app.monid.ai](https://app.monid.ai)
2. Go to [API Keys](https://app.monid.ai/access/api-keys) and generate a key
3. Copy the key (shown only once)

### 2. Install the plugin

```bash
hermes plugins install 0xrumha/hermes-monid-websearch --enable
```

### 3. Configure Hermes

Configure `MONID_API_KEY` by running `hermes tools` and following the prompts, or by adding the key to the env file printed by `hermes config env-path`. Do not paste your API key into a shell `echo` command.

Set the per-capability backends:

```bash
hermes config set web.search_backend monid
hermes config set web.extract_backend monid
```

Per-capability settings are recommended; `web.backend` is supported as a shared fallback if you intentionally want the same backend for both capabilities.

If a Hermes gateway is currently running, restart it to pick up the changes:

```bash
hermes gateway restart
```

## Usage

Once configured, all `web_search` and `web_extract` calls in Hermes will route through TinyFish:

```
You: Search for the latest news about AI agents
Hermes: [uses web_search via TinyFish]
```

```
You: Extract the content from https://example.com
Hermes: [uses web_extract via TinyFish]
```

## Configuration

Optional settings in `~/.hermes/config.yaml`:

```yaml
web:
  monid:
    base_url: "https://api.monid.ai"  # Monid API endpoint
    timeout: 60                       # Request timeout in seconds
    max_fetch_urls: 5                 # Max URLs per extract call (1-10)
    fetch_ttl: 0                      # Fetch cache hint (see below)
```

### fetch_ttl

The `fetch_ttl` option controls TinyFish fetch caching:

- **omit** — use TinyFish's default cache behaviour.
- **0** — request a live fetch, bypassing the cache.
- **positive integer** — accept cached entries younger than that many seconds.

## Trust and privacy

- **Query text and fetched URLs leave your machine** when sent to Monid/TinyFish. Never send secrets, tokenized data, or private URLs through this provider.
- **Returned content is third-party untrusted content.** Search results and fetched pages can contain prompt injection, misleading text, or malicious markup. Treat all output as untrusted.
- **TinyFish may cache fetch results by default.** Use `fetch_ttl: 0` when you need live content.

## Failure behaviour

When a Monid call fails (network error, invalid API key, upstream timeout, etc.), the error is surfaced to the caller. **Hermes does not silently fall back to another backend.** If you want fallback behaviour, configure a different backend manually.

## Pricing

- TinyFish `/search`: currently $0/call per [TinyFish docs](https://docs.tinyfish.ai/search-api)
- TinyFish `/fetch`: currently $0/call per [TinyFish docs](https://docs.tinyfish.ai/fetch-api)

**This plugin has no runtime price guard.** There are no public quota or SLA guarantees at the time of writing. Verify TinyFish pricing and terms at [TinyFish Search](https://docs.tinyfish.ai/search-api) and [TinyFish Fetch](https://docs.tinyfish.ai/fetch-api) before production use.

## Compatibility and testing

Run the provider unit tests locally:

```bash
python -m unittest -v test_provider_extract.py
```

The dispatcher integration test requires an installed `hermes-agent` or the `HERMES_AGENT_PATH` environment variable:

```bash
python -m unittest -v test_hermes_dispatcher.py
```

The dispatcher integration test is validated against the pinned hermes-agent version used by CI (currently 0.19.0) and may need adjustment for other Hermes versions.

## Troubleshooting

### "MONID_API_KEY environment variable not set"

Add your key to the env file printed by `hermes config env-path`:

```
MONID_API_KEY=[REDACTED]
```

### "Monid web search returned HTTP 401"

Your API key is invalid or expired. Generate a new one at [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys).

### Plugin not loading

1. Check the plugin is installed: `hermes plugins list --plain --no-bundled | grep monid`
2. Check it is enabled: `hermes plugins enable web-monid`
3. Restart the gateway: `hermes gateway restart`

## Related

- [hermes-tinyfish-websearch](https://github.com/ashafizullah/hermes-tinyfish-websearch) — Direct TinyFish plugin (no Monid middleman). Same free search & fetch, connects directly to `api.search.tinyfish.ai` and `api.fetch.tinyfish.ai`.

## License

MIT © Adam Suchi Hafizullah

Maintained by [0xrumha](https://github.com/0xrumha)
