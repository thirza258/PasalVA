"""Model registry reports the shuffled OpenRouter free-model pool."""

from core.config import get_settings
from services.model_registry import ModelRegistry


def test_openrouter_roles_report_the_free_model_pool():
    registry = ModelRegistry()
    for role_name in ("planner", "researcher", "auditor", "adjudicator"):
        role = registry.role(role_name)
        assert role is not None
        assert role.shuffle_models is True
        assert role.model in role.available_models
        assert len(role.available_models) > 1


def test_explicit_role_model_is_reported_as_pinned(monkeypatch):
    monkeypatch.setenv("OPENROUTER_PLANNER_MODEL", "pinned/model:free")
    get_settings.cache_clear()
    registry = ModelRegistry()

    planner = registry.role("planner")
    assert planner.model == "pinned/model:free"
    assert planner.shuffle_models is False
    assert planner.available_models == ["pinned/model:free"]

    researcher = registry.role("researcher")
    assert researcher.shuffle_models is True
    assert len(researcher.available_models) > 1