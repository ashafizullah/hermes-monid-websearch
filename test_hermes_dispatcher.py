import asyncio
import json
import os
import sys
import unittest
from unittest import mock

# ---------------------------------------------------------------------------
# Module-level path setup – honour HERMES_AGENT_PATH before any Hermes import
# ---------------------------------------------------------------------------

_hermes_agent_path = os.environ.get("HERMES_AGENT_PATH")
if _hermes_agent_path and _hermes_agent_path not in sys.path:
    sys.path.insert(0, _hermes_agent_path)

try:
    import agent.web_search_registry as web_search_registry  # type: ignore[import]
    import tools.web_tools as web_tools  # type: ignore[import]
except Exception as exc:
    _hint = (
        f"Cannot import Hermes modules ({exc}). "
        "Set HERMES_AGENT_PATH to the Hermes agent root directory."
    )
    raise RuntimeError(_hint) from exc

import provider as provider_module  # noqa: E402 – local repository module


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class HermesDispatcherExtractTest(unittest.TestCase):
    """End-to-end test: web_extract_tool dispatches to Monid via httpx.post."""

    def setUp(self):
        # Snapshot the live registry so we can restore it after the test.
        self._lock = web_search_registry._lock  # type: ignore[attr-defined]
        self._lock.acquire()
        try:
            self._orig_providers = dict(web_search_registry._providers)  # type: ignore[attr-defined]
            web_search_registry._providers.clear()  # type: ignore[attr-defined]
        finally:
            self._lock.release()

        # Build patchers.
        self._patcher_get_env = mock.patch.object(
            provider_module, "get_provider_env", return_value="[REDACTED]"
        )
        self._patcher_load_config = mock.patch.object(
            provider_module, "_load_monid_web_config", return_value={}
        )
        self._patcher_ensure = mock.patch(
            "tools.web_tools._ensure_web_plugins_loaded", return_value=None
        )
        self._patcher_web_config = mock.patch(
            "tools.web_tools._load_web_config",
            return_value={"extract_backend": "monid"},
        )

        async def _always_safe(_url):
            return True

        self._patcher_safe = mock.patch(
            "tools.web_tools.async_is_safe_url", _always_safe
        )

        # Start all patchers.
        self._patcher_get_env.start()
        self._patcher_load_config.start()
        self._patcher_ensure.start()
        self._patcher_web_config.start()
        self._patcher_safe.start()

        # Register the Monid provider.
        self._provider = provider_module.MonidWebSearchProvider()
        web_search_registry.register_provider(self._provider)

    def tearDown(self):
        # Stop patchers in reverse order.
        self._patcher_safe.stop()
        self._patcher_web_config.stop()
        self._patcher_ensure.stop()
        self._patcher_load_config.stop()
        self._patcher_get_env.stop()

        # Restore the original provider registry.
        self._lock.acquire()
        try:
            web_search_registry._providers.clear()  # type: ignore[attr-defined]
            web_search_registry._providers.update(self._orig_providers)  # type: ignore[attr-defined]
        finally:
            self._lock.release()

    def test_extract_dispatches_to_monid(self):
        response = mock.Mock()
        response.raise_for_status = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://good.example",
                        "final_url": "https://good.example",
                        "title": "Good",
                        "description": "desc",
                        "language": "en",
                        "format": "html",
                        "text": "<h1>Good</h1>",
                    }
                ],
                "errors": [
                    {
                        "url": "https://bad.example",
                        "error": "blocked",
                        "status": 403,
                    }
                ],
            }
        }

        with mock.patch("httpx.post", return_value=response) as mock_post:
            raw = asyncio.run(
                web_tools.web_extract_tool(
                    ["https://bad.example", "https://good.example"],
                    format="html",
                    char_limit=2000,
                )
            )
            parsed = json.loads(raw)
            results = parsed["results"]

        # httpx.post was called exactly once.
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args.kwargs

        # Endpoint is /fetch.
        self.assertEqual(call_kwargs["json"]["endpoint"], "/fetch")

        # URLs arrive in the submitted order.
        self.assertEqual(
            call_kwargs["json"]["input"]["urls"],
            ["https://bad.example", "https://good.example"],
        )
        self.assertEqual(call_kwargs["json"]["input"]["format"], "html")

        # Two results in the same order as the input.
        self.assertEqual(len(results), 2)

        # First result is the error for the blocked URL.
        first = results[0]
        self.assertEqual(first["url"], "https://bad.example")
        self.assertIn("blocked", first.get("error", ""))

        # Second result is the successful fetch.
        second = results[1]
        self.assertEqual(second["url"], "https://good.example")
        self.assertEqual(second["content"], "<h1>Good</h1>")
        self.assertIsNone(second.get("error"))


if __name__ == "__main__":
    unittest.main()
