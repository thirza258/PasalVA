"""LangChain tool wrappers around the Pasal API.

These are not used by the RAG pipeline (the CRAG corrective branch supersedes
the old tool-calling path), but they remain a supported way to give an
agent direct access to pasal.id. Tested so the module cannot rot unnoticed.
"""

from __future__ import annotations

import json

import pytest

import common.tooling as tooling
from tests.fakes import FakePasalService


@pytest.fixture(autouse=True)
def _fake_pasal(monkeypatch):
    service = FakePasalService(configured=True)
    tooling._pasal.cache_clear()
    monkeypatch.setattr(tooling, "_pasal", lambda: service)
    yield service
    tooling._pasal.cache_clear() if hasattr(tooling._pasal, "cache_clear") else None


def test_module_imports_without_an_api_key():
    """Regression: the module built a PasalService at import time, which raised
    on a missing key and made the module unimportable."""
    import importlib

    importlib.reload(tooling)
    assert tooling.tool_search_pasal is not None


def test_search_returns_json(_fake_pasal):
    payload = json.loads(tooling.tool_search_pasal.invoke({"query": "hak konsumen"}))
    assert payload["results"]
    assert _fake_pasal.queries == ["hak konsumen"]


def test_tools_have_descriptions_for_the_model():
    for tool in (
        tooling.tool_search_pasal,
        tooling.tool_search_peraturan,
        tooling.tool_search_hukum_detail,
    ):
        assert tool.description.strip()


def test_errors_are_returned_as_text_not_raised(monkeypatch):
    """A tool that raises breaks the agent loop; a tool that reports an error
    lets the model recover."""
    monkeypatch.setattr(
        tooling, "_pasal", lambda: FakePasalService(configured=True, fail=True)
    )
    result = tooling.tool_search_pasal.invoke({"query": "x"})
    assert result.startswith("Error executing tool:")
