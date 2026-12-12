"""Central model and provider configuration.

Each agent role can use a different model. The registry is the single place
that resolves role → provider/model, reports availability, estimates cost and
tests connectivity. Credentials are never returned: only a configured boolean
and the environment variable that should hold the secret.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.config import get_settings
from services.openrouter_client import (
    DEFAULT_FREE_MODELS,
    get_cached_free_models,
    parse_free_models,
)

logger = logging.getLogger(__name__)

ROLE_SETTINGS = {
    "planner": "OPENROUTER_PLANNER_MODEL",
    "researcher": "OPENROUTER_RESEARCHER_MODEL",
    "auditor": "OPENROUTER_AUDITOR_MODEL",
    "adjudicator": "OPENROUTER_ADJUDICATOR_MODEL",
    "embedding": "DENSE_EMBEDDING_MODEL",
    "reranker": "RERANKER_MODEL",
}

# USD per 1M tokens, illustrative and explicitly marked as estimates. Local
# providers and the free OpenRouter tier are zero-cost.
PRICE_PER_MILLION: Dict[str, Dict[str, float]] = {
    "meta-llama/llama-3.3-70b-instruct:free": {"input": 0.0, "output": 0.0},
    "mock": {"input": 0.0, "output": 0.0},
    "ollama": {"input": 0.0, "output": 0.0},
}


@dataclass
class ModelRoleConfiguration:
    role: str
    provider: str
    model: str
    base_url: str
    timeout_s: int
    max_retries: int
    temperature: float
    max_tokens: int
    api_key_env: Optional[str] = None
    configured: bool = False
    fallback_roles: List[str] = field(default_factory=list)
    available_models: List[str] = field(default_factory=list)
    shuffle_models: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role,
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "timeout_s": self.timeout_s,
            "max_retries": self.max_retries,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "api_key_env": self.api_key_env,
            "configured": self.configured,
            "fallback_roles": self.fallback_roles,
            "available_models": self.available_models,
            "shuffle_models": self.shuffle_models,
        }


class ModelRegistry:
    def __init__(self):
        self.settings = get_settings()

    def roles(self) -> List[ModelRoleConfiguration]:
        s = self.settings
        provider = s.LLM_PROVIDER
        default_model = {
            "openrouter": s.OPENROUTER_MODEL,
            "ollama": s.LLM_MODEL,
            "openai_compatible": s.OPENAI_COMPATIBLE_MODEL or s.OPENROUTER_MODEL,
            "mock": "mock",
        }.get(provider, s.LLM_MODEL)
        base_url = {
            "openrouter": s.OPENROUTER_BASE_URL,
            "ollama": s.LLM_BASE_URL,
            "openai_compatible": s.OPENAI_COMPATIBLE_BASE_URL,
            "mock": "in-process",
        }.get(provider, s.LLM_BASE_URL)
        configured = (
            provider == "mock"
            or (provider == "openrouter" and bool(s.OPENROUTER_API_KEY.strip()))
            or (provider == "openai_compatible" and bool(s.OPENAI_COMPATIBLE_API_KEY.strip()))
            or provider == "ollama"
        )
        if provider == "openrouter":
            configured_raw = str(s.OPENROUTER_FREE_MODELS or "").strip()
            if configured_raw:
                free_models = parse_free_models(configured_raw)
            else:
                # Prefer what the client discovered; never block an API route
                # on a model-list request.
                free_models = get_cached_free_models(s.OPENROUTER_BASE_URL) or list(
                    DEFAULT_FREE_MODELS
                )
        else:
            free_models = []
        shuffle_enabled = (
            provider == "openrouter"
            and bool(s.OPENROUTER_SHUFFLE_FREE_MODELS)
            and len(free_models) > 1
        )
        roles: List[ModelRoleConfiguration] = []
        for role, setting_name in ROLE_SETTINGS.items():
            if role in {"embedding", "reranker"}:
                model = getattr(s, setting_name)
                roles.append(
                    ModelRoleConfiguration(
                        role=role,
                        provider="local",
                        model=model,
                        base_url="local",
                        timeout_s=s.OPENROUTER_TIMEOUT,
                        max_retries=0,
                        temperature=0.0,
                        max_tokens=0,
                        configured=True,
                        fallback_roles=["local"],
                        available_models=[model],
                    )
                )
                continue
            if provider in {"openrouter", "openai_compatible"}:
                model = getattr(s, setting_name, "") or default_model
            else:
                model = default_model
            role_shuffle = shuffle_enabled and model == default_model
            roles.append(
                ModelRoleConfiguration(
                    role=role,
                    provider=provider,
                    model=model,
                    base_url=base_url,
                    timeout_s=s.OPENROUTER_TIMEOUT,
                    max_retries=s.OPENROUTER_MAX_RETRIES,
                    temperature=s.LLM_TEMPERATURE,
                    max_tokens=s.LLM_NUM_CTX,
                    api_key_env={
                        "openrouter": "OPENROUTER_API_KEY",
                        "openai_compatible": "OPENAI_COMPATIBLE_API_KEY",
                    }.get(provider),
                    configured=configured,
                    fallback_roles=["mock"] if provider != "mock" else [],
                    available_models=free_models if role_shuffle else [model],
                    shuffle_models=role_shuffle,
                )
            )
        return roles

    def role(self, name: str) -> Optional[ModelRoleConfiguration]:
        return next((r for r in self.roles() if r.role == name), None)

    def providers(self) -> List[Dict[str, Any]]:
        s = self.settings
        return [
            {
                "id": "openrouter",
                "name": "OpenRouter",
                "configured": bool(s.OPENROUTER_API_KEY.strip()),
                "selected": s.LLM_PROVIDER == "openrouter",
                "base_url": s.OPENROUTER_BASE_URL,
                "credential_env": "OPENROUTER_API_KEY",
                "supports_fallback": True,
            },
            {
                "id": "ollama",
                "name": "Ollama (local)",
                "configured": True,
                "selected": s.LLM_PROVIDER == "ollama",
                "base_url": s.LLM_BASE_URL,
                "credential_env": None,
                "supports_fallback": True,
            },
            {
                "id": "openai_compatible",
                "name": "OpenAI-compatible API",
                "configured": bool(s.OPENAI_COMPATIBLE_API_KEY.strip()),
                "selected": s.LLM_PROVIDER == "openai_compatible",
                "base_url": s.OPENAI_COMPATIBLE_BASE_URL,
                "credential_env": "OPENAI_COMPATIBLE_API_KEY",
                "supports_fallback": True,
            },
            {
                "id": "mock",
                "name": "Deterministic Mock",
                "configured": True,
                "selected": s.LLM_PROVIDER == "mock",
                "base_url": "in-process",
                "credential_env": None,
                "supports_fallback": False,
            },
        ]

    def estimate_cost(self, role: str, input_tokens: int, output_tokens: int) -> Dict[str, Any]:
        config = self.role(role)
        if not config:
            return {"role": role, "estimated_usd": 0.0, "note": "unknown role"}
        price = PRICE_PER_MILLION.get(config.model)
        if config.model.endswith(":free"):
            price = {"input": 0.0, "output": 0.0}
            note = "Model gratis OpenRouter; tidak ada biaya inferensi."
        elif price is None:
            price = {"input": 0.0, "output": 0.0}
            note = "Harga model tidak terdaftar; estimasi 0 dan tidak boleh dijadikan dasar penagihan."
        else:
            note = "Estimasi ilustratif; bukan harga kontrak."
        cost = (
            (max(input_tokens, 0) / 1_000_000) * price["input"]
            + (max(output_tokens, 0) / 1_000_000) * price["output"]
        )
        return {
            "role": role,
            "model": config.model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_usd": round(cost, 6),
            "note": note,
        }

    def test_connectivity(self, role: str = "adjudicator") -> Dict[str, Any]:
        config = self.role(role)
        if config is None:
            return {"role": role, "status": "unknown_role", "latency_ms": 0}
        started = time.perf_counter()
        if config.provider == "mock":
            return {"role": role, "status": "ok", "provider": "mock", "latency_ms": 0}
        if config.provider == "openrouter":
            if not config.configured:
                return {
                    "role": role,
                    "status": "not_configured",
                    "provider": "openrouter",
                    "latency_ms": 0,
                }
            try:
                import requests

                response = requests.get(
                    f"{config.base_url.rstrip('/')}/models",
                    headers={
                        "Authorization": f"Bearer {self.settings.OPENROUTER_API_KEY.strip()}"
                    },
                    timeout=min(config.timeout_s, 10),
                )
                return {
                    "role": role,
                    "status": "ok" if response.status_code == 200 else "error",
                    "provider": "openrouter",
                    "http_status": response.status_code,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
            except Exception as exc:
                return {
                    "role": role,
                    "status": "unreachable",
                    "provider": "openrouter",
                    "error": type(exc).__name__,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
        if config.provider == "openai_compatible":
            if not config.configured:
                return {
                    "role": role,
                    "status": "not_configured",
                    "provider": "openai_compatible",
                    "latency_ms": 0,
                }
            try:
                import requests

                response = requests.get(
                    f"{config.base_url.rstrip('/')}/models",
                    headers={
                        "Authorization": f"Bearer {self.settings.OPENAI_COMPATIBLE_API_KEY.strip()}"
                    },
                    timeout=min(config.timeout_s, 10),
                )
                return {
                    "role": role,
                    "status": "ok" if response.status_code == 200 else "error",
                    "provider": "openai_compatible",
                    "http_status": response.status_code,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
            except Exception as exc:
                return {
                    "role": role,
                    "status": "unreachable",
                    "provider": "openai_compatible",
                    "error": type(exc).__name__,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
        if config.provider == "ollama":
            try:
                import requests

                response = requests.get(
                    f"{config.base_url.rstrip('/')}/api/tags",
                    timeout=min(config.timeout_s, 10),
                )
                return {
                    "role": role,
                    "status": "ok" if response.status_code == 200 else "error",
                    "provider": "ollama",
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
            except Exception as exc:
                return {
                    "role": role,
                    "status": "unreachable",
                    "provider": "ollama",
                    "error": type(exc).__name__,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
        return {
            "role": role,
            "status": "unsupported_provider",
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "selected_provider": self.settings.LLM_PROVIDER,
            "providers": self.providers(),
            "roles": [r.to_dict() for r in self.roles()],
            "fallback_policy": (
                "Fallback provider tidak melewati validasi sitasi, verifikasi "
                "temporal, atau guardrails."
            ),
            "cost_estimates": {
                "currency": "USD",
                "basis": "per 1 juta token",
                "note": "Estimasi ilustratif, bukan penagihan.",
            },
        }


_model_registry: Optional[ModelRegistry] = None
_model_registry_lock = threading.Lock()


def get_model_registry() -> ModelRegistry:
    global _model_registry
    if _model_registry is None:
        with _model_registry_lock:
            if _model_registry is None:
                _model_registry = ModelRegistry()
    return _model_registry


def reset_model_registry() -> None:
    global _model_registry
    _model_registry = None