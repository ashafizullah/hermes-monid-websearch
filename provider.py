"""Monid Web Search — user plugin backed by Monid's API (TinyFish).

Routes ``web_search`` tool calls through Monid's HTTP API. Uses TinyFish
for web search and page fetches. The official TinyFish docs currently
advertise /search and /fetch as free ($0/call), but pricing can change
without notice. This plugin has no runtime price guard and no public
quota/SLA guarantees were established at the time of writing — verify
official terms before production use.

Returned search and page content is third-party untrusted content and may
contain prompt injection or misleading text. Query text and fetched URLs
leave the local machine when sent to Monid/TinyFish. Never send secrets,
tokenized data, or private URLs through this provider.

Reference: https://monid.ai/docs/api/overview

Config keys this provider responds to::

    web:
      search_backend: "monid"      # explicit per-capability
      extract_backend: "monid"     # explicit per-capability

Optional knobs (under ``web.monid`` in ``config.yaml``)::

    web:
      monid:
        base_url: "https://api.monid.ai"
        timeout: 60                   # seconds (default 60)
        max_fetch_urls: 5             # max URLs to fetch for extract (default 5)
        fetch_ttl: 0                  # fetch cache hint (see below)

``fetch_ttl`` controls TinyFish fetch caching:

* **omit** — use TinyFish's default cache behaviour.
* **0** — request a live fetch, bypassing the cache.
* **positive integer** — accept cached entries younger than that many
  seconds.

Auth: reads ``MONID_API_KEY`` via the config-aware env lookup
(:func:`agent.web_search_provider.get_provider_env`), so a key stored in
``~/.hermes/.env`` is picked up without being exported to the process env.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from agent.web_search_provider import WebSearchProvider, get_provider_env

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.monid.ai"
DEFAULT_TIMEOUT = 60
DEFAULT_MAX_FETCH_URLS = 5


def _check_provider_http_status(data: Any) -> Optional[str]:
    """Inspect ``data['providerResponse']['httpStatus']`` when present.

    Returns ``None`` if the field is absent or a 2xx status.  Returns an
    informative error string for non-2xx statuses.  Booleans are never
    treated as int to avoid ``bool`` subclassing surprises.
    """
    if not isinstance(data, dict):
        return None
    provider_response = data.get("providerResponse")
    if not isinstance(provider_response, dict):
        return None
    http_status = provider_response.get("httpStatus")
    if isinstance(http_status, bool) or not isinstance(http_status, int):
        return None
    if 200 <= http_status <= 299:
        return None
    return f"Monid provider returned HTTP {http_status}"


def _extract_error_per_url(urls: List[str], message: str) -> List[Dict[str, Any]]:
    """Return one normalized extract error dict per URL."""
    return [
        {
            "url": url,
            "title": "",
            "content": "",
            "raw_content": "",
            "metadata": {"sourceURL": url},
            "error": message,
        }
        for url in urls
    ]


def _extract_omitted_url_errors(
    omitted_urls: List[str], max_fetch: int
) -> List[Dict[str, Any]]:
    """Return normalized error dicts for URLs excluded by the fetch cap."""
    return [
        {
            "url": url,
            "title": "",
            "content": "",
            "raw_content": "",
            "metadata": {"sourceURL": url},
            "error": f"URL excluded: exceeds max_fetch_urls limit of {max_fetch}",
        }
        for url in omitted_urls
    ]


def _compose_extract_error(
    submitted_urls: List[str],
    omitted_urls: List[str],
    message: str,
    max_fetch: int,
) -> List[Dict[str, Any]]:
    """Return normalized errors for submitted_urls plus cap-omitted errors."""
    return _extract_error_per_url(submitted_urls, message) + _extract_omitted_url_errors(
        omitted_urls, max_fetch
    )

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


def _load_monid_web_config() -> Dict[str, Any]:
    """Read ``web.monid`` from config.yaml (returns {} on miss)."""
    try:
        from hermes_cli.config import load_config

        cfg = load_config()
        web_section = cfg.get("web") if isinstance(cfg, dict) else None
        monid_section = web_section.get("monid") if isinstance(web_section, dict) else None
        return monid_section if isinstance(monid_section, dict) else {}
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not load web.monid config: %s", exc)
        return {}


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class MonidWebSearchProvider(WebSearchProvider):
    """Search + extract provider backed by Monid's API (TinyFish).

    Uses TinyFish for both search and fetch — the official TinyFish docs
    currently advertise both as free ($0/call), but pricing can change
    without notice. Search returns ranked URLs with titles and snippets.
    Fetch renders JavaScript-heavy pages when needed and returns extracted
    content in the requested format.

    Trust model
    -----------
    Query text and fetched URLs leave the local machine when sent to
    Monid/TinyFish. Returned content is third-party untrusted content and
    can contain prompt injection or misleading text. Never send secrets,
    tokenized data, or private URLs through this provider.

    Failure model
    -------------
    Explicitly configured Monid failures are surfaced as errors and Hermes
    does not silently fall back to another backend. Switch the backend
    manually in config if desired.
    """

    @property
    def name(self) -> str:
        return "monid"

    @property
    def display_name(self) -> str:
        return "Monid (TinyFish) — Web Search & Fetch"

    def is_available(self) -> bool:
        """Cheap availability probe — just checks for the API key."""
        return bool(get_provider_env("MONID_API_KEY"))

    def supports_search(self) -> bool:
        return True

    def supports_extract(self) -> bool:
        return True

    # -- Search -----------------------------------------------------------

    def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        """Execute a Monid/TinyFish web search.

        Returns ``{"success": True, "data": {"web": [{title, url, description, position}, ...]}}``
        on success, ``{"success": False, "error": str}`` on failure.
        """
        try:
            from tools.interrupt import is_interrupted

            if is_interrupted():
                return {"success": False, "error": "Interrupted"}
        except Exception:  # noqa: BLE001 — interrupt module is best-effort
            pass

        api_key = get_provider_env("MONID_API_KEY")
        if not api_key:
            return {
                "success": False,
                "error": (
                    "MONID_API_KEY environment variable not set. "
                    "Get your API key at https://app.monid.ai/access/api-keys"
                ),
            }

        # Clamp limit to a reasonable range.
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = 5
        limit = max(1, min(limit, 20))

        cfg = _load_monid_web_config()
        base_url = cfg.get("base_url") if isinstance(cfg.get("base_url"), str) else DEFAULT_BASE_URL
        base_url = base_url.strip().rstrip("/") or DEFAULT_BASE_URL

        try:
            timeout = float(cfg.get("timeout", DEFAULT_TIMEOUT))
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT

        payload: Dict[str, Any] = {
            "provider": "tinyfish",
            "endpoint": "/search",
            "input": {
                "queryParams": {
                    "query": query,
                    "domain_type": "web",
                }
            },
        }

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            import httpx
        except ImportError:
            return {
                "success": False,
                "error": "httpx is not installed (required for Monid web search)",
            }

        logger.info(
            "Monid web search via %s (limit=%d, provider=tinyfish)",
            base_url, limit,
        )

        try:
            resp = httpx.post(
                f"{base_url}/v1/run",
                headers=headers,
                json=payload,
                timeout=timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else 0
            logger.warning("Monid web search HTTP %d", status)
            return {
                "success": False,
                "error": f"Monid web search returned HTTP {status}",
            }
        except httpx.RequestError as exc:
            logger.warning("Monid web search request error: %s", exc)
            return {"success": False, "error": f"Could not reach Monid: {exc}"}

        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Monid web search bad JSON: %s", exc)
            return {
                "success": False,
                "error": "Could not parse Monid API reply as JSON",
            }

        if not isinstance(data, dict):
            logger.warning(
                "Monid web search: unexpected response type %s",
                type(data).__name__,
            )
            return {
                "success": False,
                "error": f"unexpected response: expected dict, got {type(data).__name__}",
            }

        # Monid returns 200 for sync providers (like TinyFish) with the
        # result directly in the response.
        status = data.get("status")
        if status in ("FAILED", "BLOCKED", "STOPPED", "TIMED_OUT"):
            reason = data.get("reason") or "no reason"
            logger.warning("Monid web search status %s", status)
            return {"success": False, "error": f"Monid run {status}: {reason}"}
        if status in ("READY", "RUNNING", "STOPPING"):
            run_id = data.get("runId", "unknown")
            logger.warning("Monid web search status %s (runId=%s): async unsupported", status, run_id)
            return {
                "success": False,
                "error": f"Monid run {status} (runId={run_id}): async runs are unsupported for this synchronous provider",
            }

        provider_err = _check_provider_http_status(data)
        if provider_err is not None:
            logger.warning("Monid web search: %s", provider_err)
            return {"success": False, "error": provider_err}

        output = data.get("output")
        if not isinstance(output, dict):
            logger.warning("Monid web search: output is not a dict: %s", type(output).__name__)
            return {
                "success": False,
                "error": "Monid returned unexpected output format",
            }

        web_results = self._extract_results(output, limit=limit)
        if not web_results:
            return {"success": True, "data": {"web": []}}

        return {"success": True, "data": {"web": web_results}}

    # -- Extract ----------------------------------------------------------

    def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        """Fetch/extract content through TinyFish using the configured cap, max 10 URLs.

        Returns a list of result dicts on success, a list with one error dict
        per URL on failure.
        """
        requested_format = kwargs.get("format")
        if requested_format not in ("markdown", "html"):
            requested_format = "markdown"

        try:
            from tools.interrupt import is_interrupted

            if is_interrupted():
                return _extract_error_per_url(urls, "Interrupted")
        except Exception:  # noqa: BLE001
            pass

        api_key = get_provider_env("MONID_API_KEY")
        if not api_key:
            return _extract_error_per_url(
                urls,
                "MONID_API_KEY environment variable not set. "
                "Get your API key at https://app.monid.ai/access/api-keys",
            )

        cfg = _load_monid_web_config()
        base_url = cfg.get("base_url") if isinstance(cfg.get("base_url"), str) else DEFAULT_BASE_URL
        base_url = base_url.strip().rstrip("/") or DEFAULT_BASE_URL

        try:
            timeout = float(cfg.get("timeout", DEFAULT_TIMEOUT))
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT

        try:
            max_fetch = int(cfg.get("max_fetch_urls", DEFAULT_MAX_FETCH_URLS))
        except (TypeError, ValueError):
            max_fetch = DEFAULT_MAX_FETCH_URLS
        max_fetch = max(1, min(max_fetch, 10))

        submitted_urls = urls[:max_fetch]
        omitted_urls = urls[max_fetch:]

        payload: Dict[str, Any] = {
            "provider": "tinyfish",
            "endpoint": "/fetch",
            "input": {
                "urls": submitted_urls,
                "format": requested_format,
            },
        }

        fetch_ttl = cfg.get("fetch_ttl")
        if isinstance(fetch_ttl, int) and not isinstance(fetch_ttl, bool) and fetch_ttl >= 0:
            payload["input"]["ttl"] = fetch_ttl

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            import httpx
        except ImportError:
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                "httpx is not installed (required for Monid fetch)", max_fetch,
            )

        logger.info(
            "Monid web fetch via %s: %d URLs (provider=tinyfish)",
            base_url, len(submitted_urls),
        )

        try:
            resp = httpx.post(
                f"{base_url}/v1/run",
                headers=headers,
                json=payload,
                timeout=timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else 0
            logger.warning("Monid web fetch HTTP %d", status)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                f"Monid web fetch returned HTTP {status}", max_fetch,
            )
        except httpx.RequestError as exc:
            logger.warning("Monid web fetch request error: %s", exc)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                f"Could not reach Monid: {exc}", max_fetch,
            )

        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Monid web fetch bad JSON: %s", exc)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                "Could not parse Monid API reply as JSON", max_fetch,
            )

        if not isinstance(data, dict):
            logger.warning(
                "Monid web fetch: unexpected response type %s",
                type(data).__name__,
            )
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                f"unexpected response: expected dict, got {type(data).__name__}",
                max_fetch,
            )

        status = data.get("status")
        if status in ("FAILED", "BLOCKED", "STOPPED", "TIMED_OUT"):
            reason = data.get("reason") or "no reason"
            logger.warning("Monid web fetch status %s", status)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                f"Monid run {status}: {reason}", max_fetch,
            )
        if status in ("READY", "RUNNING", "STOPPING"):
            run_id = data.get("runId", "unknown")
            logger.warning("Monid web fetch status %s (runId=%s): async unsupported", status, run_id)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                f"Monid run {status} (runId={run_id}): async runs are unsupported for this synchronous provider",
                max_fetch,
            )

        provider_err = _check_provider_http_status(data)
        if provider_err is not None:
            logger.warning("Monid web fetch: %s", provider_err)
            return _compose_extract_error(
                submitted_urls, omitted_urls, provider_err, max_fetch,
            )

        output = data.get("output")
        if not isinstance(output, dict):
            logger.warning("Monid web fetch: output is not a dict: %s", type(output).__name__)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                "Monid returned unexpected output format", max_fetch,
            )

        results = output.get("results")
        if not isinstance(results, list):
            logger.warning("Monid web fetch: results is not a list: %s", type(results).__name__)
            return _compose_extract_error(
                submitted_urls, omitted_urls,
                "Monid returned unexpected results format", max_fetch,
            )

        # Index results and errors by URL (per-URL queues for duplicates).
        results_by_url: Dict[str, list] = {}
        for item in results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", "")).strip()
            if not url:
                continue
            results_by_url.setdefault(url, []).append(item)

        raw_errors = output.get("errors")
        errors_by_url: Dict[str, list] = {}
        if isinstance(raw_errors, list):
            for err in raw_errors:
                if not isinstance(err, dict):
                    continue
                url = str(err.get("url", "")).strip()
                if not url:
                    continue
                errors_by_url.setdefault(url, []).append(err)

        extracted: List[Dict[str, Any]] = []
        for url in submitted_urls:
            # Match exact item/error url using per-URL queues.
            if url in results_by_url:
                item = results_by_url[url].pop(0)
                if not results_by_url[url]:
                    del results_by_url[url]
                text = item.get("text", "")
                if not isinstance(text, str):
                    text = ""
                title = str(item.get("title", "")).strip()
                description = str(item.get("description", "")).strip()
                language = str(item.get("language", "")).strip()
                item_format = str(item.get("format", "")).strip()
                final_url = item.get("final_url") or url
                extracted.append({
                    "url": url,
                    "title": title,
                    "content": text,
                    "raw_content": text,
                    "metadata": {
                        "sourceURL": url,
                        "final_url": final_url,
                        "title": title,
                        "description": description,
                        "language": language,
                        "format": item_format or requested_format,
                    },
                    "description": description,
                    "language": language,
                })
            elif url in errors_by_url:
                err = errors_by_url[url].pop(0)
                if not errors_by_url[url]:
                    del errors_by_url[url]
                error_msg = str(err.get("error", ""))
                metadata: Dict[str, Any] = {"sourceURL": url}
                if "status" in err:
                    metadata["status"] = err["status"]
                extracted.append({
                    "url": url,
                    "title": "",
                    "content": "",
                    "raw_content": "",
                    "metadata": metadata,
                    "error": error_msg,
                })
            else:
                # Backend returned no result for this URL.
                extracted.append({
                    "url": url,
                    "title": "",
                    "content": "",
                    "raw_content": "",
                    "metadata": {"sourceURL": url},
                    "error": "extract backend returned no result",
                })

        extracted.extend(_extract_omitted_url_errors(omitted_urls, max_fetch))

        return extracted

    # -- Parsing ---------------------------------------------------------

    @staticmethod
    def _extract_results(
        output: Dict[str, Any],
        *,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """Pull a ``[{title, url, description, position}, ...]`` list out of
        TinyFish search output.
        """
        results = output.get("results")
        if not isinstance(results, list):
            return []

        normalized: List[Dict[str, Any]] = []
        for row in results[:limit]:
            if not isinstance(row, dict):
                continue
            url = str(row.get("url", "")).strip()
            if not url:
                continue
            normalized.append({
                "title": str(row.get("title", "")).strip(),
                "url": url,
                "description": str(row.get("snippet", "")).strip(),
                "position": len(normalized) + 1,
            })
        return normalized

    # -- Setup picker -----------------------------------------------------

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Monid (TinyFish) — Web Search & Fetch",
            "badge": "free",
            "tag": (
                "Web search and page fetch via TinyFish on Monid's agent "
                "infrastructure. Official TinyFish docs currently advertise "
                "search and fetch as free, but pricing can change."
            ),
            "env_vars": [
                {
                    "key": "MONID_API_KEY",
                    "prompt": "Monid API key",
                    "url": "https://app.monid.ai/access/api-keys",
                },
            ],
        }
