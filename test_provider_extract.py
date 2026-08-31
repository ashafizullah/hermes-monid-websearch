import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


class FakeWebSearchProvider:
    pass


def fake_get_provider_env(name):
    return "[REDACTED]" if name == "MONID_API_KEY" else None


def load_provider():
    agent_module = types.ModuleType("agent")
    agent_module.__path__ = []
    web_search_provider_module = types.ModuleType("agent.web_search_provider")
    web_search_provider_module.WebSearchProvider = FakeWebSearchProvider
    web_search_provider_module.get_provider_env = fake_get_provider_env
    agent_module.web_search_provider = web_search_provider_module

    spec = importlib.util.spec_from_file_location(
        "monid_provider_under_test",
        Path(__file__).resolve().with_name("provider.py"),
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load provider.py")

    provider_module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(
        sys.modules,
        {
            "agent": agent_module,
            "agent.web_search_provider": web_search_provider_module,
            "hermes_cli": types.ModuleType("hermes_cli"),
            "hermes_cli.config": types.ModuleType("hermes_cli.config"),
        },
    ):
        spec.loader.exec_module(provider_module)
        provider_module._load_monid_web_config = lambda: {}
    return provider_module


class FakeHTTPStatusError(Exception):
    def __init__(self, message="", *, response=None):
        super().__init__(message)
        self.response = response


class FakeRequestError(Exception):
    pass


class MonidExtractContractTest(unittest.TestCase):
    def test_extract_accepts_format_and_returns_plain_result_list(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://example.com",
                        "title": "Example Domain",
                        "text": "<html>Example Domain</html>",
                        "description": "Example content",
                        "language": "en",
                        "final_url": "https://www.example.com/final",
                        "format": "html",
                    }
                ]
            }
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ) as post:
            results = provider_module.MonidWebSearchProvider().extract(
                ["https://example.com"],
                format="html",
            )

        post.assert_called_once()
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["endpoint"], "/fetch")
        self.assertEqual(payload["input"]["format"], "html")
        self.assertIs(type(results), list)
        self.assertGreater(len(results), 0)
        self.assertTrue(
            {"url", "title", "content", "raw_content", "metadata"}.issubset(
                results[0]
            )
        )

        metadata = results[0]["metadata"]
        self.assertEqual(metadata["sourceURL"], "https://example.com")
        self.assertEqual(metadata["final_url"], "https://www.example.com/final")
        self.assertEqual(metadata["title"], "Example Domain")
        self.assertEqual(metadata["description"], "Example content")
        self.assertEqual(metadata["language"], "en")
        self.assertEqual(metadata["format"], "html")


class MonidExtractPartialFailureTest(unittest.TestCase):
    def test_partial_fetch_failure_preserves_errors_in_response_order(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://good.example",
                        "title": "Good Page",
                        "text": "Good content here",
                        "description": "A good page",
                        "language": "en",
                    }
                ],
                "errors": [
                    {
                        "url": "https://bad.example",
                        "error": "page_not_found",
                        "status": 404,
                    }
                ],
            }
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ) as post:
            results = provider_module.MonidWebSearchProvider().extract(
                ["https://bad.example", "https://good.example"],
                format="markdown",
            )

        self.assertEqual(len(results), 2)

        bad = results[0]
        self.assertEqual(bad["url"], "https://bad.example")
        self.assertIn("page_not_found", bad.get("error", ""))
        self.assertEqual(bad.get("content"), "")
        self.assertEqual(bad.get("raw_content"), "")
        self.assertIsInstance(bad.get("metadata"), dict)

        good = results[1]
        self.assertEqual(good["url"], "https://good.example")
        self.assertEqual(good["content"], "Good content here")
        self.assertFalse("error" in good)

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["input"]["urls"], ["https://bad.example", "https://good.example"])
        self.assertEqual(payload["input"]["format"], "markdown")


class MonidExtractFetchCapTest(unittest.TestCase):
    def test_configured_fetch_cap_never_silently_drops_urls(self):
        provider_module = load_provider()
        provider_module._load_monid_web_config = lambda: {"max_fetch_urls": 1}

        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://first.example",
                        "title": "First Page",
                        "text": "First content",
                        "description": "First desc",
                        "language": "en",
                    }
                ],
                "errors": [],
            }
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ) as post:
            results = provider_module.MonidWebSearchProvider().extract(
                ["https://first.example", "https://second.example"],
            )

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["input"]["urls"], ["https://first.example"])

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://first.example")
        self.assertEqual(results[0]["content"], "First content")

        second = results[1]
        self.assertEqual(second["url"], "https://second.example")
        self.assertIn("max_fetch_urls", second.get("error", ""))
        self.assertEqual(second["title"], "")
        self.assertEqual(second["content"], "")
        self.assertEqual(second["raw_content"], "")
        self.assertIsInstance(second["metadata"], dict)
        self.assertEqual(second["metadata"]["sourceURL"], "https://second.example")


class MonidExtractCappedBatchFailureTest(unittest.TestCase):
    def test_capped_batch_failure_distinguishes_unsubmitted_urls(self):
        provider_module = load_provider()
        provider_module._load_monid_web_config = lambda: {"max_fetch_urls": 1}

        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock(side_effect=FakeRequestError("timed out"))

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}):
            results = provider_module.MonidWebSearchProvider().extract(
                ["https://submitted.example", "https://never-submitted.example"],
            )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://submitted.example")
        self.assertEqual(results[1]["url"], "https://never-submitted.example")

        for item in results:
            with self.subTest(url=item["url"]):
                for key in ("url", "title", "content", "raw_content", "metadata", "error"):
                    self.assertIn(key, item)
                self.assertEqual(item["title"], "")
                self.assertEqual(item["content"], "")
                self.assertEqual(item["raw_content"], "")
                self.assertIsInstance(item["metadata"], dict)
                self.assertEqual(item["metadata"]["sourceURL"], item["url"])

        self.assertIn("timed out", results[0]["error"])
        self.assertIn("max_fetch_urls", results[1]["error"])
        self.assertNotIn("timed out", results[1]["error"])


class MonidExtractMissingApiKeyTest(unittest.TestCase):
    def test_missing_api_key_returns_one_shaped_error_per_url(self):
        provider_module = load_provider()
        url_a = "https://aaa.example"
        url_b = "https://bbb.example"

        with mock.patch.object(
            provider_module, "get_provider_env", return_value=""
        ):
            results = provider_module.MonidWebSearchProvider().extract(
                [url_a, url_b]
            )

        self.assertEqual(len(results), 2)

        for item, expected_url in zip(results, [url_a, url_b]):
            with self.subTest(url=expected_url):
                for key in ("url", "title", "content", "raw_content", "metadata", "error"):
                    self.assertIn(key, item)
                self.assertEqual(item["url"], expected_url)
                self.assertEqual(item["title"], "")
                self.assertEqual(item["content"], "")
                self.assertEqual(item["raw_content"], "")
                self.assertIsInstance(item["metadata"], dict)
                self.assertEqual(item["metadata"]["sourceURL"], expected_url)
                self.assertIn("MONID_API_KEY", item["error"])


class MonidExtractWholeCallFailureShapingTest(unittest.TestCase):
    def test_whole_call_failures_are_shaped_per_url(self):
        provider_module = load_provider()
        url_a = "https://alpha.example"
        url_b = "https://bravo.example"

        cases = [
            {
                "label": "interrupted",
                "mocks": lambda mod: mod.patch(
                    "monid_provider_under_test.MonidWebSearchProvider.extract"
                ),
                "setup_interrupt": True,
                "setup_bad_json": False,
                "expect_error_substring": "Interrupted",
            },
            {
                "label": "bad_json",
                "mocks": lambda mod: None,
                "setup_interrupt": False,
                "setup_bad_json": True,
                "expect_error_substring": "parse",
            },
        ]

        for case in cases:
            with self.subTest(label=case["label"]):
                httpx_module = types.ModuleType("httpx")
                httpx_module.HTTPStatusError = FakeHTTPStatusError
                httpx_module.RequestError = FakeRequestError
                httpx_module.post = mock.Mock()

                if case["setup_interrupt"]:
                    mock_response = mock.Mock()
                    mock_response.json.return_value = {
                        "output": {"results": [], "errors": []}
                    }
                    httpx_module.post.return_value = mock_response

                    tools_interrupt_mod = types.ModuleType("tools.interrupt")
                    tools_interrupt_mod.is_interrupted = mock.Mock(return_value=True)
                    extra_modules = {
                        "tools": types.ModuleType("tools"),
                        "tools.interrupt": tools_interrupt_mod,
                    }
                    with mock.patch.dict(sys.modules, {"httpx": httpx_module, **extra_modules}):
                        results = provider_module.MonidWebSearchProvider().extract(
                            [url_a, url_b],
                        )
                elif case["setup_bad_json"]:
                    mock_response = mock.Mock()
                    mock_response.json.side_effect = ValueError("invalid JSON: syntax error")
                    mock_response.raise_for_status = mock.Mock()
                    httpx_module.post.return_value = mock_response

                    with mock.patch.dict(sys.modules, {"httpx": httpx_module}):
                        results = provider_module.MonidWebSearchProvider().extract(
                            [url_a, url_b],
                        )

                self.assertEqual(len(results), 2, "Expected exactly 2 results")
                self.assertEqual(results[0]["url"], url_a)
                self.assertEqual(results[1]["url"], url_b)

                for idx, (item, expected_url) in enumerate(
                    zip(results, [url_a, url_b])
                ):
                    with self.subTest(url=expected_url, idx=idx):
                        for key in ("url", "title", "content", "raw_content", "metadata", "error"):
                            self.assertIn(key, item, f"Missing key '{key}' in result for {expected_url}")
                        self.assertEqual(item["title"], "")
                        self.assertEqual(item["content"], "")
                        self.assertEqual(item["raw_content"], "")
                        self.assertIsInstance(item["metadata"], dict)
                        self.assertEqual(item["metadata"]["sourceURL"], expected_url)
                        self.assertIn(
                            case["expect_error_substring"],
                            item["error"],
                            f"Error for {expected_url} does not mention '{case['expect_error_substring']}': {item['error']}",
                        )


class MonidExtractLifecycleTest(unittest.TestCase):
    def test_lifecycle_blocked_and_ready_return_normalized_errors(self):
        provider_module = load_provider()
        cases = [
            {
                "label": "BLOCKED",
                "status_code": 200,
                "json_body": {
                    "status": "BLOCKED",
                    "reason": "free endpoint disabled",
                    "controls": [{"type": "policy"}],
                },
                "expect_key": "BLOCKED",
                "expect_value": "free endpoint disabled",
            },
            {
                "label": "READY",
                "status_code": 202,
                "json_body": {
                    "status": "READY",
                    "runId": "run_123",
                },
                "expect_key": "READY",
                "expect_value": "run_123",
            },
        ]

        for case in cases:
            with self.subTest(label=case["label"]):
                httpx_module = types.ModuleType("httpx")
                httpx_module.HTTPStatusError = FakeHTTPStatusError
                httpx_module.RequestError = FakeRequestError
                httpx_module.post = mock.Mock()

                response = mock.Mock()
                response.status_code = case["status_code"]
                response.json.return_value = case["json_body"]

                with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
                    httpx_module,
                    "post",
                    return_value=response,
                ) as post:
                    results = provider_module.MonidWebSearchProvider().extract(
                        ["https://a.example", "https://b.example"],
                    )

                self.assertEqual(len(results), 2, f"Expected 2 results for {case['label']}")
                for idx, url in enumerate(["https://a.example", "https://b.example"]):
                    item = results[idx]
                    self.assertEqual(item["url"], url, f"URL mismatch at index {idx}")
                    self.assertIn("error", item, f"Missing 'error' key at index {idx}")
                    self.assertIn(case["expect_key"], item["error"], f"Status {case['expect_key']} not in error")
                    self.assertIn(case["expect_value"], item["error"], f"Value {case['expect_value']} not in error")
                    self.assertEqual(item["title"], "")
                    self.assertEqual(item["content"], "")
                    self.assertEqual(item["raw_content"], "")
                    self.assertIsInstance(item["metadata"], dict)
                    self.assertEqual(item["metadata"]["sourceURL"], url)


class MonidSearchLoggingTest(unittest.TestCase):
    def test_search_does_not_log_raw_query(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        sensitive_query = "[REDACTED]"

        response = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://example.com",
                        "title": "Example",
                        "text": "Content",
                        "description": "Desc",
                        "language": "en",
                    }
                ]
            }
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), \
             mock.patch.object(httpx_module, "post", return_value=response) as post, \
             mock.patch.object(provider_module.logger, "info") as mock_info:
            result = provider_module.MonidWebSearchProvider().search(sensitive_query)

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["input"]["queryParams"]["query"], sensitive_query)

        self.assertTrue(result["success"])

        all_args_str = " ".join(
            str(a) for call in mock_info.call_args_list for a in call.args
        )
        self.assertNotIn(sensitive_query, all_args_str)


class MonidExtractTtlZeroTest(unittest.TestCase):
    def test_fetch_ttl_zero_is_forwarded_for_live_fetch(self):
        provider_module = load_provider()
        provider_module._load_monid_web_config = lambda: {"fetch_ttl": 0}

        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "output": {
                "results": [
                    {
                        "url": "https://ttl-zero.example",
                        "title": "TTL Zero Page",
                        "text": "Fresh content",
                        "description": "No cache",
                        "language": "en",
                    }
                ]
            }
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ) as post:
            results = provider_module.MonidWebSearchProvider().extract(
                ["https://ttl-zero.example"],
            )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://ttl-zero.example")
        self.assertEqual(results[0]["content"], "Fresh content")

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["endpoint"], "/fetch")
        self.assertIn("ttl", payload["input"])
        self.assertEqual(payload["input"]["ttl"], 0)


class MonidSearchBlockedLifecycleTest(unittest.TestCase):
    def test_search_blocked_returns_failure_with_status_and_reason(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "status": "BLOCKED",
            "reason": "policy denied",
            "controls": [{"type": "policy"}],
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ):
            result = provider_module.MonidWebSearchProvider().search("test query")

        self.assertFalse(result["success"])
        self.assertIn("BLOCKED", result["error"])
        self.assertIn("policy denied", result["error"])


class MonidSearchCompleted429Test(unittest.TestCase):
    def test_search_completed_with_429_provider_response_fails(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "status": "COMPLETED",
            "providerResponse": {"httpStatus": 429},
            "output": {"results": []},
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ):
            result = provider_module.MonidWebSearchProvider().search("test query")

        self.assertFalse(result["success"])
        self.assertIn("429", result["error"])


class MonidExtractCompleted500Test(unittest.TestCase):
    def test_extract_completed_with_500_provider_response_returns_error_per_url(self):
        provider_module = load_provider()
        url_a = "https://alpha.example"
        url_b = "https://bravo.example"

        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "status": "COMPLETED",
            "providerResponse": {"httpStatus": 500},
            "output": {"results": []},
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), mock.patch.object(
            httpx_module,
            "post",
            return_value=response,
        ):
            results = provider_module.MonidWebSearchProvider().extract(
                [url_a, url_b],
            )

        self.assertEqual(len(results), 2)

        for idx, item in enumerate(results):
            with self.subTest(idx=idx, url=item["url"]):
                self.assertIn("error", item)
                self.assertIn("500", item["error"])
                self.assertEqual(item["title"], "")
                self.assertEqual(item["content"], "")
                self.assertEqual(item["raw_content"], "")
                self.assertIsInstance(item["metadata"], dict)

        self.assertEqual(results[0]["url"], url_a)
        self.assertEqual(results[1]["url"], url_b)


class MonidSearchExtractErrorMatrixTest(unittest.TestCase):
    URLS = ["https://alpha.example", "https://bravo.example"]

    def _run_search(self, provider_module, httpx_module):
        return provider_module.MonidWebSearchProvider().search("matrix query")

    def _run_extract(self, provider_module, httpx_module):
        return provider_module.MonidWebSearchProvider().extract(list(self.URLS))

    CASES = [
        {
            "label": "malformed_list",
            "setup": "malformed_list",
            "search_expect_success": False,
            "search_expect_error_fragment": "unexpected response",
            "extract_expect_count": 2,
            "extract_expect_error_fragment": "unexpected response",
        },
        {
            "label": "request_timeout",
            "setup": "request_timeout",
            "search_expect_success": False,
            "search_expect_error_fragment": "timed out",
            "extract_expect_count": 2,
            "extract_expect_error_fragment": "timed out",
        },
        {
            "label": "http_503",
            "setup": "http_503",
            "search_expect_success": False,
            "search_expect_error_fragment": "503",
            "extract_expect_count": 2,
            "extract_expect_error_fragment": "503",
        },
        {
            "label": "empty_results",
            "setup": "empty_results",
            "search_expect_success": True,
            "search_expect_error_fragment": None,
            "extract_expect_count": 2,
            "extract_expect_error_fragment": "no result",
        },
    ]

    def _setup_httpx(self, case_label):
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        if case_label == "malformed_list":
            response = mock.Mock()
            response.json.return_value = ["malformed"]
            response.raise_for_status = mock.Mock()
            httpx_module.post.return_value = response
        elif case_label == "request_timeout":
            httpx_module.post.side_effect = FakeRequestError("timed out")
        elif case_label == "http_503":
            resp = mock.Mock()
            resp.status_code = 503
            resp.text = "service unavailable"
            httpx_module.post.side_effect = FakeHTTPStatusError(
                "503", response=resp
            )
        elif case_label == "empty_results":
            response = mock.Mock()
            response.json.return_value = {
                "output": {"results": []}
            }
            httpx_module.post.return_value = response

        return httpx_module

    def test_search_error_matrix(self):
        for case in self.CASES:
            with self.subTest(label=case["label"]):
                provider_module = load_provider()
                httpx_module = self._setup_httpx(case["label"])

                with mock.patch.dict(sys.modules, {"httpx": httpx_module}):
                    result = self._run_search(provider_module, httpx_module)

                if case["search_expect_success"] is not None:
                    self.assertEqual(
                        result["success"], case["search_expect_success"]
                    )
                if case["search_expect_error_fragment"]:
                    self.assertIn(
                        case["search_expect_error_fragment"], result["error"]
                    )

    def test_extract_error_matrix(self):
        for case in self.CASES:
            with self.subTest(label=case["label"]):
                provider_module = load_provider()
                httpx_module = self._setup_httpx(case["label"])

                with mock.patch.dict(sys.modules, {"httpx": httpx_module}):
                    results = self._run_extract(provider_module, httpx_module)

                self.assertEqual(len(results), case["extract_expect_count"])

                for idx, item in enumerate(results):
                    with self.subTest(idx=idx, url=item["url"]):
                        self.assertEqual(item["url"], self.URLS[idx])
                        for key in (
                            "url",
                            "title",
                            "content",
                            "raw_content",
                            "metadata",
                            "error",
                        ):
                            self.assertIn(key, item)
                        self.assertEqual(item["title"], "")
                        self.assertEqual(item["content"], "")
                        self.assertEqual(item["raw_content"], "")
                        self.assertIsInstance(item["metadata"], dict)
                        self.assertEqual(
                            item["metadata"]["sourceURL"], self.URLS[idx]
                        )
                        if case["extract_expect_error_fragment"]:
                            self.assertIn(
                                case["extract_expect_error_fragment"],
                                item["error"],
                            )

    def test_extract_order_matches_input_urls(self):
        for case in self.CASES:
            with self.subTest(label=case["label"]):
                provider_module = load_provider()
                httpx_module = self._setup_httpx(case["label"])

                with mock.patch.dict(sys.modules, {"httpx": httpx_module}):
                    results = self._run_extract(provider_module, httpx_module)

                for idx, item in enumerate(results):
                    self.assertEqual(item["url"], self.URLS[idx])


class MonidSearchHttpStatusErrorRedactionTest(unittest.TestCase):
    """HTTPStatusError in search() must not leak provider response body text."""

    def test_search_error_neither_returns_nor_leaks_response_body(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        fake_response = mock.Mock()
        fake_response.status_code = 400
        fake_response.text = "provider echoed [REDACTED]"

        httpx_module.post.side_effect = FakeHTTPStatusError(response=fake_response)

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), \
             mock.patch.object(provider_module.logger, "warning") as mock_warn:
            result = provider_module.MonidWebSearchProvider().search("sensitive query")

        self.assertFalse(result["success"])
        self.assertIn("400", result["error"])
        self.assertNotIn("[REDACTED]", result["error"])

        warn_args_str = " ".join(
            str(a) for call in mock_warn.call_args_list for a in call.args
        )
        self.assertNotIn("[REDACTED]", warn_args_str)


class MonidExtractHttpStatusErrorRedactionTest(unittest.TestCase):
    """HTTPStatusError in extract() must not leak provider response body text."""

    def test_extract_error_neither_returns_nor_leaks_response_body(self):
        provider_module = load_provider()
        url_a = "https://alpha.example"
        url_b = "https://bravo.example"

        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        fake_response = mock.Mock()
        fake_response.status_code = 400
        fake_response.text = "provider echoed [REDACTED]"

        httpx_module.post.side_effect = FakeHTTPStatusError(response=fake_response)

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), \
             mock.patch.object(provider_module.logger, "warning") as mock_warn:
            results = provider_module.MonidWebSearchProvider().extract(
                [url_a, url_b],
            )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], url_a)
        self.assertEqual(results[1]["url"], url_b)

        for idx, item in enumerate(results):
            with self.subTest(idx=idx, url=item["url"]):
                self.assertIn("error", item)
                self.assertIn("400", item["error"])
                self.assertNotIn("[REDACTED]", item["error"])

        warn_args_str = " ".join(
            str(a) for call in mock_warn.call_args_list for a in call.args
        )
        self.assertNotIn("[REDACTED]", warn_args_str)


class MonidSearchTerminalLifecycleLoggingTest(unittest.TestCase):
    """search() lifecycle terminal logging must not leak the provider reason."""

    def test_search_blocked_terminal_logger_excludes_reason(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "status": "BLOCKED",
            "reason": "[REDACTED]",
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), \
             mock.patch.object(httpx_module, "post", return_value=response), \
             mock.patch.object(provider_module.logger, "warning") as mock_warn:
            result = provider_module.MonidWebSearchProvider().search("test query")

        self.assertFalse(result["success"])
        self.assertIn("BLOCKED", result["error"])
        self.assertIn("[REDACTED]", result["error"])

        warn_args_str = " ".join(
            str(a) for call in mock_warn.call_args_list for a in call.args
        )
        self.assertIn("BLOCKED", warn_args_str)
        self.assertNotIn("[REDACTED]", warn_args_str)


class MonidExtractTerminalLifecycleLoggingTest(unittest.TestCase):
    """extract() lifecycle terminal logging must not leak the provider reason."""

    URLS = ["https://alpha.example", "https://bravo.example"]

    def test_extract_failed_terminal_logger_excludes_reason(self):
        provider_module = load_provider()
        httpx_module = types.ModuleType("httpx")
        httpx_module.HTTPStatusError = FakeHTTPStatusError
        httpx_module.RequestError = FakeRequestError
        httpx_module.post = mock.Mock()

        response = mock.Mock()
        response.json.return_value = {
            "status": "FAILED",
            "reason": "[REDACTED]",
        }

        with mock.patch.dict(sys.modules, {"httpx": httpx_module}), \
             mock.patch.object(httpx_module, "post", return_value=response), \
             mock.patch.object(provider_module.logger, "warning") as mock_warn:
            results = provider_module.MonidWebSearchProvider().extract(
                list(self.URLS),
            )

        self.assertEqual(len(results), 2)
        for item in results:
            with self.subTest(url=item["url"]):
                self.assertIn("FAILED", item["error"])
                self.assertIn("[REDACTED]", item["error"])

        warn_args_str = " ".join(
            str(a) for call in mock_warn.call_args_list for a in call.args
        )
        self.assertIn("FAILED", warn_args_str)
        self.assertNotIn("[REDACTED]", warn_args_str)


if __name__ == "__main__":
    unittest.main()
