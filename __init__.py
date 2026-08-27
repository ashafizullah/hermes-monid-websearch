"""Monid web search plugin — user plugin backed by Monid's API (TinyFish).

``provider.py`` holds the provider class, ``__init__.py::register(ctx)``
registers an instance with the plugin context.
"""

from __future__ import annotations

from .provider import MonidWebSearchProvider


def register(ctx) -> None:
    """Register the Monid Web Search provider with the plugin context."""
    ctx.register_web_search_provider(MonidWebSearchProvider())
