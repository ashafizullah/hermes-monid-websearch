"""Monid Web Search — user plugin backed by Monid's API (TinyFish).

Routes ``web_search`` tool calls through Monid's HTTP API. Uses TinyFish
for free web search and page fetches. No search or extract fees — TinyFish
is $0/call for both ``/search`` and ``/fetch``.

Reference: https://monid.ai/docs/api/overview

Config keys this provider responds to::

    web:
      search_backend: "monid"      # explicit per-capability
      backend: "monid"             # shared fallback

Optional knobs (under ``web.monid`` in ``config.yaml``)::

    web:
      monid:
        base_url: "https://api.monid.ai"
        timeout: 60                   # seconds (default 60)
        max_fetch_urls: 5             # max URLs to fetch for extract (default 5)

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

    Uses TinyFish for both search and fetch — both are $0/call. Search
    returns ranked URLs with titles and snippets. Fetch renders pages in
    a real browser and returns clean Markdown.

    No LLM in the loop — TinyFish is a deterministic search/fetch service,
    so results are actual web content, not model-generated summaries.

    Trust model
    -----------
    TinyFish returns real web content. URLs are real, titles and snippets
    are extracted from actual pages. Safer than LLM-backed search for
    untrusted input.
    """

    @property
    def name(self) -> str:
        return "monid"

    @property
    def display_name(self) -> str:
        return "Monid (TinyFish) — Free Web Search & Fetch"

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
            "Monid web search via %s: '%s' (limit=%d, provider=tinyfish)",
            base_url, query, limit,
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
            body = ""
            try:
                body = exc.response.text[:300] if exc.response is not None else ""
            except Exception:  # noqa: BLE001
                body = ""
            logger.warning("Monid web search HTTP %d: %s", status, body)
            return {
                "success": False,
                "error": f"Monid web search returned HTTP {status}: {body}".rstrip(),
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

        # Monid returns 200 for sync providers (like TinyFish) with the
        # result directly in the response.
        if data.get("status") == "FAILED":
            reason = data.get("reason") or "unknown error"
            logger.warning("Monid web search failed: %s", reason)
            return {"success": False, "error": f"Monid run failed: {reason}"}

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

    def extract(self, urls: List[str]) -> Dict[str, Any]:
        """Fetch and extract clean Markdown from up to 10 URLs via TinyFish.

        Returns ``{"success": True, "results": [{url, title, content, ...}]}``
        on success, ``{"success": False, "error": str}`` on failure.
        """
        try:
            from tools.interrupt import is_interrupted

            if is_interrupted():
                return {"success": False, "error": "Interrupted"}
        except Exception:  # noqa: BLE001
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

        urls = urls[:max_fetch]

        payload: Dict[str, Any] = {
            "provider": "tinyfish",
            "endpoint": "/fetch",
            "input": {
                "urls": urls,
                "format": "markdown",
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
                "error": "httpx is not installed (required for Monid fetch)",
            }

        logger.info(
            "Monid web fetch via %s: %d URLs (provider=tinyfish)",
            base_url, len(urls),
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
            body = ""
            try:
                body = exc.response.text[:300] if exc.response is not None else ""
            except Exception:  # noqa: BLE001
                body = ""
            logger.warning("Monid web fetch HTTP %d: %s", status, body)
            return {
                "success": False,
                "error": f"Monid web fetch returned HTTP {status}: {body}".rstrip(),
            }
        except httpx.RequestError as exc:
            logger.warning("Monid web fetch request error: %s", exc)
            return {"success": False, "error": f"Could not reach Monid: {exc}"}

        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Monid web fetch bad JSON: %s", exc)
            return {
                "success": False,
                "error": "Could not parse Monid API reply as JSON",
            }

        if data.get("status") == "FAILED":
            reason = data.get("reason") or "unknown error"
            logger.warning("Monid web fetch failed: %s", reason)
            return {"success": False, "error": f"Monid run failed: {reason}"}

        output = data.get("output")
        if not isinstance(output, dict):
            logger.warning("Monid web fetch: output is not a dict: %s", type(output).__name__)
            return {
                "success": False,
                "error": "Monid returned unexpected output format",
            }

        results = output.get("results")
        if not isinstance(results, list):
            logger.warning("Monid web fetch: results is not a list: %s", type(results).__name__)
            return {
                "success": False,
                "error": "Monid returned unexpected results format",
            }

        extracted: List[Dict[str, Any]] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", "")).strip()
            if not url:
                continue
            text = item.get("text", "")
            if not isinstance(text, str):
                text = ""
            extracted.append({
                "url": url,
                "title": str(item.get("title", "")).strip(),
                "content": text,
                "description": str(item.get("description", "")).strip(),
                "language": str(item.get("language", "")).strip(),
            })

        errors = output.get("errors")
        if isinstance(errors, list) and errors:
            logger.warning("Monid web fetch: %d URL(s) failed: %s", len(errors), errors)

        return {"success": True, "results": extracted}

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
            "name": "Monid (TinyFish) — Free Web Search & Fetch",
            "badge": "free",
            "tag": (
                "Free web search and page fetch via TinyFish on Monid's agent "
                "infrastructure. No search or extract fees."
            ),
            "env_vars": [
                {
                    "key": "MONID_API_KEY",
                    "prompt": "Monid API key",
                    "url": "https://app.monid.ai/access/api-keys",
                },
            ],
        }
