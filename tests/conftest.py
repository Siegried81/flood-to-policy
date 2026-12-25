"""Suite-wide guard: no test may reach a paid service with a real key.

`src/__init__.py` loads the project's `.env` on import, so a developer's real
keys are in `os.environ` for every test. `rag.complete` asks Claude first
whenever `ANTHROPIC_API_KEY` is set, and Groq whenever any `GROQ_API_KEY*` is,
so any test that exercises the provider chain without clearing them - the
`/api/ask` 502 test, a UI test that drafts a section - would spend paid credit
and pass or fail on the network. CI has none of these, so clearing them
everywhere is also what makes a local run mean what a CI run means. A test that
wants a provider sets a fake key with `monkeypatch.setenv`.
"""

from __future__ import annotations

import pytest

from src.rag import GROQ_KEY_VARS
from tests.network_guard import offline_guard, register_marker  # noqa: F401  (autouse fixture)

_CLEARED = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_SIMPLE_MODEL",
    *GROQ_KEY_VARS,
)


@pytest.fixture(autouse=True)
def _no_real_provider_keys(monkeypatch):
    for name in _CLEARED:
        monkeypatch.delenv(name, raising=False)


def pytest_configure(config):
    register_marker(config)
