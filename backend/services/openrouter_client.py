"""OpenRouter client for LLM orchestration in Indonesian Legal Intelligence.

Supports OpenRouter free models (e.g. meta-llama/llama-3.3-70b-instruct:free,
google/gemini-2.0-flash-exp:free, deepseek/deepseek-r1:free) with automatic retry,
structured JSON output extraction, and graceful fallback for testing/offline environments.
"""

from __future__ import annotations

import json
import logging
import random
import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Sequence, Type, TypeVar
import requests

from pydantic import BaseModel
from core.config import get_settings
from core.reliability import CircuitBreaker, ExternalAPIError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_FREE_MODEL = "meta/muse-ember-1.1:free"

# Last-resort pool used only when discovery fails and no explicit list is
# configured. Free model ids rotate frequently; discovery is the primary path.
DEFAULT_FREE_MODELS: List[str] = [
    "meta/muse-ember-1.1:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "recursive/flint-v1.1:free",
    "~recursive/flint-latest:free",
    "liquid/lfm-3-1.7b:free",
]

_FREE_MODEL_CACHE: Dict[str, tuple[float, List[str]]] = {}
_FREE_MODEL_CACHE_LOCK = threading.Lock()


def parse_free_models(raw: Optional[str], default_model: Optional[str] = None) -> List[str]:
    """Parse a comma-separated model list, dedupe it, and keep the default."""
    models: List[str] = []
    if default_model and default_model.strip():
        models.append(default_model.strip())
    for candidate in (raw or "").split(","):
        model = candidate.strip()
        if model and model not in models:
            models.append(model)
    return models


def _filter_free_models(entries: Sequence[Dict[str, Any]]) -> List[str]:
    """Keep free text models that accept the parameters this client sends."""
    models: List[str] = []
    for entry in entries:
        model_id = str(entry.get("id") or "")
        if not model_id.endswith(":free"):
            continue
        architecture = entry.get("architecture") or {}
        outputs = architecture.get("output_modalities") or []
        if outputs and "text" not in outputs:
            continue
        params = set(entry.get("supported_parameters") or [])
        if params:
            # chat_completion always sends temperature and max_tokens;
            # generate_structured also sends response_format.
            if "temperature" not in params:
                continue
            if not ({"max_tokens", "max_completion_tokens"} & params):
                continue
            if not ({"response_format", "structured_outputs"} & params):
                continue
        if model_id not in models:
            models.append(model_id)
    return models


def discover_free_models(
    base_url: str,
    api_key: Optional[str] = None,
    *,
    timeout: int = 10,
    ttl_s: int = 3600,
) -> List[str]:
    """Discover live ``:free`` models from OpenRouter, cached per base URL."""
    cache_key = base_url.rstrip("/")
    now = time.time()
    with _FREE_MODEL_CACHE_LOCK:
        cached = _FREE_MODEL_CACHE.get(cache_key)
        if cached and now - cached[0] < ttl_s:
            return list(cached[1])

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    try:
        response = requests.get(
            f"{cache_key}/models",
            headers=headers,
            timeout=timeout,
        )
        if response.status_code != 200:
            logger.warning(
                "OpenRouter model discovery failed with HTTP %d", response.status_code
            )
            return []
        entries = (response.json() or {}).get("data") or []
        models = _filter_free_models(entries)
    except (requests.RequestException, ValueError) as exc:
        logger.warning("OpenRouter model discovery failed: %s", exc)
        return []

    if models:
        with _FREE_MODEL_CACHE_LOCK:
            _FREE_MODEL_CACHE[cache_key] = (time.time(), list(models))
    return models


def get_cached_free_models(base_url: str) -> Optional[List[str]]:
    """Return a previously discovered pool without making a network call."""
    with _FREE_MODEL_CACHE_LOCK:
        cached = _FREE_MODEL_CACHE.get(base_url.rstrip("/"))
        return list(cached[1]) if cached else None


class FreeModelPool:
    """Thread-safe shuffled rotation over OpenRouter free model ids.

    Every full cycle is reshuffled, so load is spread across the pool rather
    than replaying one fixed order. Consecutive picks never repeat when the pool
    has more than one entry.
    """

    def __init__(self, models: Sequence[str], *, rng: Optional[random.Random] = None):
        self._models = list(dict.fromkeys(m.strip() for m in models if m and m.strip()))
        if not self._models:
            raise ValueError("FreeModelPool requires at least one model")
        self._rng = rng or random.Random()
        self._lock = threading.Lock()
        self._queue: Deque[str] = deque()
        self._last: Optional[str] = None
        self._refill_locked()

    @property
    def models(self) -> List[str]:
        return list(self._models)

    def __len__(self) -> int:
        return len(self._models)

    def _refill_locked(self) -> None:
        shuffled = list(self._models)
        self._rng.shuffle(shuffled)
        if len(shuffled) > 1 and shuffled[0] == self._last:
            shuffled[0], shuffled[1] = shuffled[1], shuffled[0]
        self._queue.extend(shuffled)

    def next(self) -> str:
        with self._lock:
            if not self._queue:
                self._refill_locked()
            model = self._queue.popleft()
            self._last = model
            return model


def clean_json_text(text: str) -> str:
    """Strip markdown code blocks and whitespace to extract valid JSON."""
    text = text.strip()
    # Match ```json ... ``` or ``` ... ```
    pattern = r"```(?:json)?\s*([\s\S]*?)\s*```"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text


class OpenRouterClient:
    """Client for OpenRouter OpenAI-compatible chat completions API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        default_model: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
        shuffle_models: Optional[bool] = None,
        model_pool: Optional[Sequence[str]] = None,
        rng: Optional[random.Random] = None,
    ):
        settings = get_settings()
        self.provider = settings.LLM_PROVIDER
        if self.provider == "openai_compatible":
            self.api_key = (
                api_key
                if api_key is not None
                else settings.OPENAI_COMPATIBLE_API_KEY
            )
            self.base_url = (
                base_url
                or settings.OPENAI_COMPATIBLE_BASE_URL
                or "https://api.openai.com/v1"
            ).rstrip("/")
            self.default_model = (
                default_model
                or settings.OPENAI_COMPATIBLE_MODEL
                or settings.OPENROUTER_MODEL
                or DEFAULT_FREE_MODEL
            )
        elif self.provider == "ollama":
            self.api_key = api_key if api_key is not None else ""
            self.base_url = (
                base_url or settings.LLM_BASE_URL
            ).rstrip("/")
            self.default_model = (
                default_model or settings.LLM_MODEL or DEFAULT_FREE_MODEL
            )
        else:
            self.api_key = (
                api_key if api_key is not None else settings.OPENROUTER_API_KEY
            )
            self.base_url = (
                base_url or settings.OPENROUTER_BASE_URL or "https://openrouter.ai/api/v1"
            ).rstrip("/")
            self.default_model = (
                default_model or settings.OPENROUTER_MODEL or DEFAULT_FREE_MODEL
            )
        self.timeout = timeout or settings.OPENROUTER_TIMEOUT
        self.max_retries = max_retries or settings.OPENROUTER_MAX_RETRIES

        # An explicit default_model is a deliberate pin (role override), so
        # shuffling is opt-in unless the caller passes a pool explicitly.
        if shuffle_models is None:
            shuffle_models = bool(
                getattr(settings, "OPENROUTER_SHUFFLE_FREE_MODELS", False)
            ) and default_model is None
        self.shuffle_models = bool(shuffle_models and self.provider == "openrouter")
        self.model_pool: Optional[FreeModelPool] = None
        self.model_pool_source = "single"
        if self.shuffle_models:
            pool_source = "explicit"
            if model_pool is not None:
                candidates = list(model_pool)
            else:
                configured_raw = str(
                    getattr(settings, "OPENROUTER_FREE_MODELS", "") or ""
                ).strip()
                if configured_raw:
                    candidates = parse_free_models(configured_raw)
                    pool_source = "config"
                else:
                    discovered: List[str] = []
                    if (
                        getattr(settings, "OPENROUTER_DISCOVER_FREE_MODELS", False)
                        and self.is_configured
                    ):
                        discovered = discover_free_models(
                            self.base_url,
                            self.api_key,
                            timeout=min(self.timeout, 10),
                            ttl_s=getattr(
                                settings, "OPENROUTER_FREE_MODELS_TTL_S", 3600
                            ),
                        )
                    if discovered:
                        candidates = discovered
                        pool_source = "discovered"
                    else:
                        candidates = list(DEFAULT_FREE_MODELS)
                        pool_source = "fallback"
            deduped = list(
                dict.fromkeys(m.strip() for m in candidates if m and m.strip())
            )
            if len(deduped) > 1:
                self.model_pool = FreeModelPool(deduped, rng=rng)
                self.model_pool_source = pool_source
            else:
                # A single model has nothing to shuffle; keep the pin.
                self.shuffle_models = False

        # Execution metadata for observability; never includes prompts or keys.
        # Thread-local so concurrent requests cannot read each other's usage.
        self._call_meta = threading.local()
        self._breaker = CircuitBreaker(
            "openrouter", failure_threshold=5, recovery_timeout_s=30.0
        )

    @property
    def last_call_metadata(self) -> Dict[str, Any]:
        return dict(getattr(self._call_meta, "value", {}) or {})

    @last_call_metadata.setter
    def last_call_metadata(self, value: Dict[str, Any]) -> None:
        self._call_meta.value = dict(value or {})

    @property
    def is_configured(self) -> bool:
        if self.provider == "mock":
            return False
        if self.provider == "ollama":
            return True
        return bool(self.api_key and self.api_key.strip())

    def _headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/thirza258/PasalVA",
            "X-Title": "PasalVA Indonesian Legal Intelligence",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key.strip()}"
        return headers

    def _resolve_model(self, model: Optional[str] = None) -> str:
        """Pick the model for the next call.

        ``None`` and the configured default mean "use the shuffled free pool";
        any other explicit value is a role pin and is left untouched.
        """
        if self.model_pool is None:
            return model or self.default_model
        if model is None or model == self.default_model:
            return self.model_pool.next()
        return model

    def _pool_metadata(self) -> Dict[str, Any]:
        return {
            "model_pool_size": len(self.model_pool) if self.model_pool else 1,
            "model_shuffled": bool(self.model_pool),
            "model_pool_source": self.model_pool_source,
        }

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        response_format: Optional[Dict[str, str]] = None,
    ) -> str:
        """Call OpenRouter completions with exponential backoff retries."""
        requested_model = model or self.default_model
        target_model = requested_model

        if not self.is_configured:
            logger.info("LLM provider not configured; using fallback mock orchestrator")
            self.last_call_metadata = {
                "provider": "mock",
                "model": target_model,
                "fallback": "not_configured",
                "model_shuffled": False,
            }
            return self._mock_completion(messages, target_model)

        if self.provider == "ollama":
            return self._ollama_completion(
                messages,
                target_model,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        target_model = self._resolve_model(model)
        url = f"{self.base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        last_error = None
        last_status: Optional[int] = None
        for attempt in range(1, self.max_retries + 1):
            # Each retry moves to the next shuffled free model. Repeating the
            # same model after a 429 only burns the backoff window.
            if attempt > 1 and self.model_pool is not None:
                target_model = self.model_pool.next()
                payload["model"] = target_model
            try:
                self._breaker.before_call()
            except ExternalAPIError:
                logger.warning("OpenRouter circuit is open; using mock fallback")
                self.last_call_metadata = {
                    "provider": "mock",
                    "model": target_model,
                    "fallback": "circuit_open",
                    **self._pool_metadata(),
                }
                return self._mock_completion(messages, target_model)
            try:
                response = requests.post(
                    url,
                    headers=self._headers(),
                    json=dict(payload),
                    timeout=self.timeout,
                )
                if response.status_code == 200:
                    self._breaker.record_success()
                    data = response.json()
                    choices = data.get("choices", [])
                    usage = data.get("usage") or {}
                    self.last_call_metadata = {
                        "provider": "openrouter",
                        "model": target_model,
                        "requested_model": requested_model,
                        "fallback": None,
                        "http_status": 200,
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "completion_tokens": usage.get("completion_tokens"),
                        "total_tokens": usage.get("total_tokens"),
                        **self._pool_metadata(),
                    }
                    if choices and isinstance(choices[0], dict):
                        message = choices[0].get("message") or {}
                        content = message.get("content")
                        if content is None:
                            logger.warning(
                                "OpenRouter returned null content for model %s",
                                target_model,
                            )
                            # Reasoning-heavy free models can spend the whole
                            # budget on reasoning and emit no answer. Retry on
                            # another model instead of returning an empty page.
                            if self.model_pool is not None and attempt < self.max_retries:
                                continue
                            return ""
                        return str(content).strip()
                    return ""

                # A rate limit or a model that no longer exists is specific to
                # that model id; rotate immediately without waiting.
                if response.status_code == 429 and self.model_pool is not None:
                    self._breaker.record_failure()
                    last_status = response.status_code
                    logger.warning(
                        "OpenRouter rate limited %s; rotating to next free model",
                        target_model,
                    )
                    continue
                if response.status_code in (400, 404) and self.model_pool is not None:
                    self._breaker.record_failure()
                    last_status = response.status_code
                    logger.warning(
                        "OpenRouter model %s unavailable or rejected the request; rotating to next free model",
                        target_model,
                    )
                    continue

                # Rate limit (429) or transient server errors (500, 502, 503)
                if response.status_code in (429, 500, 502, 503):
                    self._breaker.record_failure()
                    last_status = response.status_code
                    wait_time = min(2 ** attempt, 8)
                    logger.warning(
                        "OpenRouter HTTP %d on attempt %d/%d; retrying in %ds",
                        response.status_code,
                        attempt,
                        self.max_retries,
                        wait_time,
                    )
                    time.sleep(wait_time)
                    continue

                # 4xx (bad key, unavailable model, invalid request) is not
                # retryable. Falling back immediately avoids wasting minutes of
                # backoff on a deterministic failure.
                logger.error(
                    "OpenRouter API error HTTP %d: %s",
                    response.status_code,
                    response.text[:300],
                )
                self.last_call_metadata = {
                    "provider": "mock",
                    "model": target_model,
                    "requested_model": requested_model,
                    "fallback": f"http_{response.status_code}",
                    "upstream_error": response.text[:300],
                    **self._pool_metadata(),
                }
                return self._mock_completion(messages, target_model)

            except requests.RequestException as exc:
                self._breaker.record_failure()
                last_error = exc
                wait_time = attempt * 2
                logger.warning(
                    "OpenRouter network error on attempt %d/%d: %s; retrying in %ds",
                    attempt,
                    self.max_retries,
                    exc,
                    wait_time,
                )
                time.sleep(wait_time)

        logger.error("OpenRouter call failed after %d retries: %s", self.max_retries, last_error)
        self.last_call_metadata = {
            "provider": "mock",
            "model": target_model,
            "requested_model": requested_model,
            "fallback": (
                "network_failure"
                if last_error
                else (f"http_{last_status}" if last_status else "retries_exhausted")
            ),
            "upstream_error": type(last_error).__name__ if last_error else None,
            **self._pool_metadata(),
        }
        return self._mock_completion(messages, target_model)

    def generate_structured(
        self,
        messages: List[Dict[str, str]],
        schema: Type[T],
        model: Optional[str] = None,
        temperature: float = 0.1,
    ) -> T:
        """Prompt the LLM and parse output into a Pydantic model."""
        target_model = model or self.default_model

        # Append schema instructions to system or user message
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        instruction = (
            f"\n\nInstruksi Format: Jawaban WAJIB berupa JSON valid yang sesuai skema JSON Schema berikut:\n"
            f"```json\n{schema_json}\n```\n"
            "Keluarkan HANYA JSON tanpa penjelasan lain di luar blok kode JSON."
        )

        augmented_messages = list(messages)
        if augmented_messages:
            last_msg = dict(augmented_messages[-1])
            last_msg["content"] = last_msg["content"] + instruction
            augmented_messages[-1] = last_msg

        raw_text = self.chat_completion(
            augmented_messages,
            model=target_model,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

        cleaned = clean_json_text(raw_text)
        try:
            parsed = json.loads(cleaned)
            return schema.model_validate(parsed)
        except Exception as exc:
            logger.warning(
                "Failed to parse structured JSON from model (%s): %s\nRaw output: %s",
                exc,
                cleaned[:200],
                raw_text[:200],
            )
            # Try parsing using default fields if possible
            try:
                return schema.model_validate({})
            except Exception:
                raise ValueError(f"Could not parse valid {schema.__name__} from LLM output: {exc}")

    def _ollama_completion(
        self,
        messages: List[Dict[str, str]],
        model: str,
        *,
        temperature: float,
        max_tokens: int,
    ) -> str:
        """Call a local Ollama server through its native chat API."""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        last_error: Optional[BaseException] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                self._breaker.before_call()
            except ExternalAPIError:
                self.last_call_metadata = {
                    "provider": "mock",
                    "model": model,
                    "fallback": "circuit_open",
                }
                return self._mock_completion(messages, model)
            try:
                response = requests.post(url, json=payload, timeout=self.timeout)
                if response.status_code == 200:
                    data = response.json()
                    self._breaker.record_success()
                    self.last_call_metadata = {
                        "provider": "ollama",
                        "model": model,
                        "fallback": None,
                        "http_status": 200,
                        "prompt_tokens": data.get("prompt_eval_count"),
                        "completion_tokens": data.get("eval_count"),
                    }
                    return str((data.get("message") or {}).get("content") or "").strip()
                last_error = RuntimeError(f"Ollama HTTP {response.status_code}")
                self._breaker.record_failure()
            except requests.RequestException as exc:
                last_error = exc
                self._breaker.record_failure()
            if attempt < self.max_retries:
                time.sleep(min(2 ** attempt, 8))
        logger.error("Ollama call failed: %s", last_error)
        self.last_call_metadata = {
            "provider": "mock",
            "model": model,
            "fallback": "ollama_unreachable",
        }
        return self._mock_completion(messages, model)

    @staticmethod
    def _mock_query(messages: List[Dict[str, str]]) -> str:
        content = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        marker = "Pertanyaan Pengguna:\n"
        if marker not in content:
            marker = "Pertanyaan:\n"
        if marker in content:
            content = content.split(marker, 1)[1]
        for stop in (
            "\n\nRiwayat",
            "\n\nJawaban:",
            "\n\nWAJIB",
            "\n\nInstruksi Format",
            "\n\nKonteks Tanggal",
            "\n\nCatatan Auditor",
            "\n\nBukti Hukum",
            "<untrusted_legal_source",
        ):
            content = content.split(stop, 1)[0]
        return content.strip()

    @staticmethod
    def _mock_analysis(query: str) -> Dict[str, Any]:
        lower = query.lower()
        domains: List[str] = []
        issues: List[str] = []
        entities: List[str] = []
        parties: List[str] = []
        concepts: List[str] = []
        mentioned: List[str] = []
        if any(word in lower for word in ("phk", "mutasi", "karyawan", "pekerja", "pesangon", "upah")):
            domains.append("employment_law")
            issues.extend(
                ["kewenangan pengusaha melakukan mutasi", "alasan sah pemutusan hubungan kerja"]
                if "mutasi" in lower
                else ["pemutusan hubungan kerja", "hak pesangon dan kompensasi"]
            )
            entities.extend(["pengusaha", "pekerja"])
            parties.extend(["employer", "employee"])
        if any(word in lower for word in ("kuhp", "pidana", "pencemaran", "fitnah", "penghinaan")):
            domains.append("criminal_law")
            issues.extend(
                ["keberlakuan KUHP lama", "dasar hukum pencemaran nama baik", "berlakunya KUHP baru"]
            )
            entities.extend(["pelaku", "korban", "KUHP"])
            concepts.extend(["pencemaran nama baik", "KUHP lama vs baru"])
        if any(word in lower for word in ("ite", "elektronik", "medsos", "internet")):
            domains.append("cyber_law")
            issues.append("ketentuan UU ITE dan perubahan")
            concepts.append("Pasal 27A UU ITE")
        if any(word in lower for word in ("konsumen", "barang", "garansi", "klausula", "struk")):
            domains.append("consumer_protection")
            issues.append("klausula baku dan hak konsumen")
            concepts.append("klausula baku")
            parties.extend(["consumer", "business"])
        if not domains:
            domains = ["general_indonesian_law"]
        if not issues:
            issues = ["analisis dasar hukum"]
        import re as _re

        for match in _re.findall(
            r"(?:UU|PP|Perpres|Peraturan Pemerintah|Undang-Undang)\s*(?:No\.?|Nomor)?\s*\d+(?:\s*Tahun\s*\d{4})?",
            query,
            flags=_re.IGNORECASE,
        ):
            mentioned.append(match.strip())
        temporal_signals = [
            word
            for word in ("berlaku", "dicabut", "diubah", "masih", "2026", "tahun")
            if word in lower
        ]
        return {
            "intent": "legal_analysis",
            "jurisdiction": "Indonesia",
            "domain": domains,
            "entities": entities,
            "legal_entities": entities,
            "parties": parties,
            "temporal_context": {
                "as_of_date": "2026-11-14",
                "temporal_signals": temporal_signals,
            },
            "legal_issues": issues,
            "main_question": query,
            "mentioned_regulations": mentioned,
            "relevant_concepts": concepts or issues,
            "required_evidence": [
                "Peraturan perundang-undangan yang berlaku",
                "Peraturan pelaksana terkait",
                "Yurisprudensi bila relevan",
            ],
            "research_subtasks": issues[:3],
            "requires_multi_hop": len(issues) > 1,
            "requires_case_law": any(word in lower for word in ("putusan", "yurisprudensi", "mutasi")),
            "requires_implementing_regulations": True,
            "requires_amendment_check": True,
            "requires_temporal_verification": True,
            "confidence": 0.55,
        }

    @staticmethod
    def _mock_plan(query: str, analysis: Dict[str, Any]) -> Dict[str, Any]:
        tasks = []
        for index, issue in enumerate(analysis.get("legal_issues", [])[:4], start=1):
            tasks.append(
                {
                    "subquery": f"Ketentuan hukum Indonesia mengenai {issue}",
                    "required_evidence": f"Pasal peraturan dan peraturan pelaksana tentang {issue}",
                    "retrieval_strategy": "hierarchical",
                    "domains": analysis.get("domain", []),
                    "priority": index,
                    "required": index == 1,
                    "source_restrictions": [],
                }
            )
        if analysis.get("requires_case_law"):
            tasks.append(
                {
                    "subquery": f"Yurisprudensi mengenai {query}",
                    "required_evidence": "Putusan pengadilan yang relevan",
                    "retrieval_strategy": "graph",
                    "domains": analysis.get("domain", []),
                    "priority": len(tasks) + 1,
                    "required": False,
                    "source_restrictions": [],
                }
            )
        return {
            "tasks": tasks,
            "concurrency_limit": min(4, max(1, len(tasks))),
            "research_depth": "standard",
            "requires_additional_retrieval": False,
            "requires_amendment_check": True,
            "requires_temporal_check": True,
            "notes": ["Rencana deterministik mode offline."],
        }

    @staticmethod
    def _mock_legal_answer(query: str, user_msg: str) -> str:
        import re as _re

        sources: List[str] = []
        excerpts: List[str] = []
        blocks = _re.findall(
            r"<untrusted_legal_source[^>]*>([\s\S]*?)</untrusted_legal_source>",
            user_msg,
        )
        for block in blocks:
            source_match = _re.search(r"Sumber:\s*([^\n]+)", block)
            if source_match:
                source = source_match.group(1).strip()
                if source and source not in sources:
                    sources.append(source)
            text_match = _re.search(r"Teks:\s*([\s\S]+)", block)
            if text_match:
                text = " ".join(text_match.group(1).split())
                if text and text not in excerpts:
                    excerpts.append(text)
        if not blocks:
            for match in _re.finditer(r"Sumber:\s*([^\n]+)", user_msg):
                source = match.group(1).strip()
                if source and source not in sources:
                    sources.append(source)
            for match in _re.finditer(r"Teks:\s*([\s\S]{0,260})", user_msg):
                text = " ".join(match.group(1).split())
                if text and text not in excerpts:
                    excerpts.append(text)
        sources = sources[:8]
        excerpts = excerpts[:5]
        source_lines = "\n".join(f"- {source}" for source in sources) or "- Tidak ada sumber yang dapat diverifikasi."
        excerpt_lines = "\n\n".join(f"- {excerpt[:240]}" for excerpt in excerpts) or "- Tidak ada kutipan yang dapat ditampilkan."
        return (
            "## Ringkasan Eksekutif\n"
            "Mode deterministik offline digunakan karena model generatif tidak tersedia. "
            "Jawaban ini merangkum bukti yang berhasil diambil dan tidak membuat kesimpulan hukum "
            "melampaui teks yang tersedia.\n\n"
            f"## Isu Hukum\n- {query}\n\n"
            "## Peraturan yang Berlaku\n"
            f"{source_lines}\n\n"
            "## Pasal yang Relevan\n"
            f"{source_lines}\n\n"
            "## Interpretasi Hukum\n"
            "Kutipan bukti berikut ditampilkan sebagai teks sumber, bukan tafsiran AI:\n\n"
            f"{excerpt_lines}\n\n"
            "## Hubungan Antarperaturan\n"
            "Hubungan amendemen, pencabutan, implementasi, dan interpretasi diperiksa "
            "oleh verifikasi temporal dan graf; lihat panel bukti.\n\n"
            "## Potensi Konflik\n"
            "Konflik yang terdeteksi dilaporkan secara eksplisit oleh auditor. Mode offline "
            "tidak menambahkan konflik yang tidak didukung bukti.\n\n"
            "## Risiko Hukum\n"
            "- Mode offline tidak melakukan penalaran generatif penuh.\n"
            "- Kesimpulan definitif memerlukan model yang tersedia dan verifikasi profesional.\n\n"
            "## Kesimpulan\n"
            "Tidak ada kesimpulan hukum definitif yang dibuat dalam mode fallback. "
            "Gunakan sumber dan kutipan di atas untuk penelitian lebih lanjut.\n\n"
            "## Sumber dan Rujukan\n"
            f"{source_lines}\n"
        )

    def _mock_completion(self, messages: List[Dict[str, str]], model: str) -> str:
        """Deterministic, query-aware response for offline development.

        The mock must not invent facts. It produces a structured analysis based
        on the actual question and, for answer generation, an extractive summary
        of the evidence included in the prompt.
        """
        user_msg = "\n".join(
            m["content"] for m in messages if m.get("role") == "user"
        )
        user_lower = user_msg.lower()
        query = self._mock_query(messages)

        if "skema json schema" in user_lower or "json valid" in user_lower or "schema" in user_lower:
            analysis = self._mock_analysis(query)
            if "legal_issues" in user_lower or "intent" in user_lower:
                return json.dumps(analysis, ensure_ascii=False)
            if "tasks" in user_lower or "rencanakan strategi riset" in user_lower or "planner" in user_lower:
                return json.dumps(self._mock_plan(query, analysis), ensure_ascii=False)

        return self._mock_legal_answer(query, user_msg)


class OpenRouterChatAdapter:
    """LangChain-compatible wrapper around OpenRouterClient."""

    def __init__(self, client: Optional[OpenRouterClient] = None, model: Optional[str] = None):
        self.client = client or OpenRouterClient()
        self.model = model or self.client.default_model
        self.prompts: List[str] = []

    def invoke(self, prompt: Any) -> Any:
        import types
        text = prompt if isinstance(prompt, str) else getattr(prompt, "content", str(prompt))
        self.prompts.append(text)
        messages = [{"role": "user", "content": text}]
        content = self.client.chat_completion(messages, model=self.model)
        return types.SimpleNamespace(content=content)

    def with_structured_output(self, schema: Any) -> Any:
        adapter = self

        class _StructuredInvoker:
            def invoke(self, prompt: Any) -> Any:
                text = prompt if isinstance(prompt, str) else getattr(prompt, "content", str(prompt))
                adapter.prompts.append(text)
                messages = [{"role": "user", "content": text}]
                return adapter.client.generate_structured(messages, schema, model=adapter.model)

        return _StructuredInvoker()

