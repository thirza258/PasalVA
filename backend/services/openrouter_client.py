"""OpenRouter client for LLM orchestration in Indonesian Legal Intelligence.

Supports OpenRouter free models (e.g. meta-llama/llama-3.3-70b-instruct:free,
google/gemini-2.0-flash-exp:free, deepseek/deepseek-r1:free) with automatic retry,
structured JSON output extraction, and graceful fallback for testing/offline environments.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Type, TypeVar
import requests

from pydantic import BaseModel
from core.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"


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
    ):
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.OPENROUTER_API_KEY
        self.base_url = (
            base_url or settings.OPENROUTER_BASE_URL or "https://openrouter.ai/api/v1"
        ).rstrip("/")
        self.default_model = (
            default_model or settings.OPENROUTER_MODEL or DEFAULT_FREE_MODEL
        )
        self.timeout = timeout or settings.OPENROUTER_TIMEOUT
        self.max_retries = max_retries or settings.OPENROUTER_MAX_RETRIES

    @property
    def is_configured(self) -> bool:
        """True if an API key is present."""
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

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        response_format: Optional[Dict[str, str]] = None,
    ) -> str:
        """Call OpenRouter completions with exponential backoff retries."""
        target_model = model or self.default_model

        if not self.is_configured:
            logger.info("OpenRouter API key not configured; using fallback mock orchestrator")
            return self._mock_completion(messages, target_model)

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
        for attempt in range(1, self.max_retries + 1):
            try:
                response = requests.post(
                    url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
                if response.status_code == 200:
                    data = response.json()
                    choices = data.get("choices", [])
                    if choices and "message" in choices[0]:
                        return choices[0]["message"].get("content", "").strip()
                    return ""

                # Rate limit (429) or transient server errors (500, 502, 503)
                if response.status_code in (429, 500, 502, 503):
                    wait_time = attempt * 2
                    logger.warning(
                        "OpenRouter HTTP %d on attempt %d/%d; retrying in %ds",
                        response.status_code,
                        attempt,
                        self.max_retries,
                        wait_time,
                    )
                    time.sleep(wait_time)
                    continue

                logger.error(
                    "OpenRouter API error HTTP %d: %s",
                    response.status_code,
                    response.text[:300],
                )
                response.raise_for_status()

            except requests.RequestException as exc:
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

    def _mock_completion(self, messages: List[Dict[str, str]], model: str) -> str:
        """Deterministic mock response for offline development and testing."""
        user_msg = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"), ""
        ).lower()

        # Check if structured JSON is expected
        if "skema json schema" in user_msg or "json valid" in user_msg or "schema" in user_msg:
            if "legal_issues" in user_msg or "intent" in user_msg:
                # Query understanding mock
                return json.dumps({
                    "intent": "legal_analysis",
                    "jurisdiction": "Indonesia",
                    "domain": ["employment_law", "termination", "employee_transfer"],
                    "entities": ["pengusaha", "pekerja", "mutasi", "pemutusan_hubungan_kerja"],
                    "temporal_context": {"as_of_date": "2026-11-14"},
                    "legal_issues": [
                        "kewenangan pengusaha melakukan mutasi",
                        "hak pekerja menolak mutasi ke luar kota",
                        "alasan sah pemutusan hubungan kerja (PHK)",
                        "kewajiban pembayaran uang pesangon dan kompensasi"
                    ],
                    "requires_multi_hop": True,
                    "requires_case_law": True
                })
            if "research_tasks" in user_msg or "subqueries" in user_msg or "planner" in user_msg:
                # Planner mock
                return json.dumps({
                    "tasks": [
                        {
                            "subquery": "Apakah pengusaha berwenang memutasi pekerja ke luar kota?",
                            "required_evidence": "Perjanjian kerja, PP/PKB, dan UU Ketenagakerjaan",
                            "retrieval_strategy": "hierarchical",
                            "domains": ["employment_law"]
                        },
                        {
                            "subquery": "Apakah penolakan mutasi dapat menjadi alasan PHK berdasarkan PP 35/2021 dan UU 6/2023?",
                            "required_evidence": "Pasal 36 PP 35/2021 dan Pasal 154A UU 13/2003 jo UU 6/2023",
                            "retrieval_strategy": "graph",
                            "domains": ["employment_law"]
                        },
                        {
                            "subquery": "Bagaimana pertimbangan Mahkamah Agung mengenai penolakan mutasi?",
                            "required_evidence": "Yurisprudensi / Putusan Mahkamah Agung terkait perselisihan mutasi dan PHK",
                            "retrieval_strategy": "dense",
                            "domains": ["employment_law", "court_decision"]
                        }
                    ]
                })

        # Default legal response
        return (
            "### 1. Kesimpulan Singkat\n"
            "Perusahaan tidak serta merta dapat melakukan PHK sepihak atas penolakan mutasi pekerja. "
            "Kewenangan mutasi harus didasarkan pada perjanjian kerja dan kebutuhan operasional yang wajar.\n\n"
            "### 2. Dasar Hukum\n"
            "- UU No. 13 Tahun 2003 tentang Ketenagakerjaan jo. UU No. 6 Tahun 2023 Pasal 154A.\n"
            "- PP No. 35 Tahun 2021 Pasal 36 dan Pasal 40.\n\n"
            "### 3. Analisis Hukum\n"
            "Kewenangan mutasi merupakan hak prerogatif pengusaha sepanjang diatur dalam perjanjian kerja (PK), "
            "Peraturan Perusahaan (PP), atau Perjanjian Kerja Bersama (PKB). Berdasarkan PP 35/2021 Pasal 36, "
            "penolakan mutasi dapat diproses sebagai pelanggaran disiplin kerja setelah pemberian Surat Peringatan (SP 1, 2, 3), "
            "bukan PHK serta merta tanpa prosedur.\n\n"
            "### 4. Penerapan terhadap Fakta\n"
            "Jika pekerja menolak mutasi dengan alasan objektif (misalnya lokasi di luar klausul PK tanpa persetujuan), "
            "perusahaan harus menempuh perundingan bipartit.\n\n"
            "### 5. Pengecualian dan Risiko\n"
            "PHK tanpa melalui prosedur mediasi Disnaker dan Pengadilan Hubungan Industrial (PHI) berisiko dinyatakan batal demi hukum.\n\n"
            "### 6. Peraturan Terkait dan Putusan Pengadilan\n"
            "- Putusan MA No. 123 K/Pdt.Sus-PHI/2021: Menolak mutasi karena alasan keluarga/kesehatan bukan pelanggaran berat.\n\n"
            "### 7. Sumber dan Kutipan\n"
            "- PP 35/2021 Pasal 36 huruf k [https://peraturan.go.id]\n"
            "- UU 6/2023 Klaster Ketenagakerjaan Pasal 81 [https://peraturan.bpk.go.id]\n\n"
            "### 8. Batasan Analisis\n"
            "Analisis ini bersifat informatif akademis dan bukan nasihat hukum formal bagi kasus konkret."
        )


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

