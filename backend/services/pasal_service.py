"""Client for the pasal.id legal-search API.

Changes from the original:

* ``__init__`` raised ``ValueError`` when no API key was configured — but the
  default key was the literal string ``"Secret Key"``, which is truthy, so the
  guard never fired and every request went out with a bogus bearer token and
  came back 401. The key is now genuinely optional at construction and
  :meth:`is_configured` lets callers skip the live path cleanly.
* Each call opened a fresh TCP connection; a pooled ``requests.Session`` with
  retries replaces that.
* ``get_metadata_from_response`` crashed with ``AttributeError`` when a result
  carried no ``metadata`` key (``metadata["frbr_uri"] = ...`` on ``None``).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from core.config import get_settings
from core.reliability import CircuitBreaker, ExternalAPIError

logger = logging.getLogger(__name__)


class PasalAPIError(RuntimeError):
    """The Pasal API could not be reached or returned an error."""


class PasalNotConfigured(PasalAPIError):
    """No API key is configured, so the live API cannot be used."""


class PasalService:
    def __init__(self, session: Optional[requests.Session] = None):
        settings = get_settings()
        self.settings = settings
        self.base_url = settings.PASAL_BASE_URL.rstrip("/")
        self.api_key = (settings.PASAL_API_KEY or "").strip()
        self.timeout = settings.PASAL_TIMEOUT
        self.min_request_interval = settings.PASAL_MIN_REQUEST_INTERVAL

        self._last_request_time = 0.0
        self._lock = threading.Lock()
        self._session = session or self._build_session(settings.PASAL_MAX_RETRIES)
        self._breaker = CircuitBreaker(
            "pasal_api", failure_threshold=5, recovery_timeout_s=30.0
        )

        if not self.is_configured():
            logger.warning(
                "PASAL_API_KEY is not set — live pasal.id lookups are disabled. "
                "The app will answer from the seeded corpus only."
            )

    @staticmethod
    def _build_session(max_retries: int) -> requests.Session:
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry

        session = requests.Session()
        retry = Retry(
            total=max_retries,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET"]),
        )
        adapter = HTTPAdapter(max_retries=retry, pool_maxsize=4)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def is_configured(self) -> bool:
        return bool(self.api_key)

    # -- transport ----------------------------------------------------------

    def _throttle(self) -> None:
        with self._lock:
            elapsed = time.time() - self._last_request_time
            if elapsed < self.min_request_interval:
                time.sleep(self.min_request_interval - elapsed)
            self._last_request_time = time.time()

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.is_configured():
            raise PasalNotConfigured("PASAL_API_KEY is not set")

        url = f"{self.base_url}/{path.lstrip('/')}"
        self._throttle()
        try:
            self._breaker.before_call()
        except ExternalAPIError as exc:
            raise PasalAPIError(f"Pasal API circuit is open: {exc}") from exc
        try:
            response = self._session.get(
                url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                params=params or None,
                timeout=self.timeout,
            )
            response.raise_for_status()
            self._breaker.record_success()
            return response.json()
        except requests.exceptions.RequestException as exc:
            self._breaker.record_failure()
            raise PasalAPIError(f"Pasal API request to {url} failed: {exc}") from exc
        except ValueError as exc:
            raise PasalAPIError(f"Pasal API returned non-JSON from {url}: {exc}") from exc

    # -- endpoints ----------------------------------------------------------

    def search_pasal(
        self,
        query: str,
        type: Optional[str] = None,
        limit: Optional[int] = None,
        **_ignored: Any,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {"q": query}
        if type is not None:
            params["type"] = type
        if limit is not None:
            # The API caps /search at 20; sending more is a 4xx, not a bigger page.
            params["limit"] = min(int(limit), 20)
        return self._get("/search", params)

    def search_peraturan(
        self,
        type: Optional[str] = None,
        year: Optional[int] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        **_ignored: Any,
    ) -> Dict[str, Any]:
        params = {
            key: value
            for key, value in (
                ("type", type),
                ("year", year),
                ("status", status),
                ("limit", limit),
                ("offset", offset),
            )
            if value is not None
        }
        return self._get("/laws", params)

    def search_hukum_detail(self, frbr_uri: str, **_ignored: Any) -> Dict[str, Any]:
        return self._get(f"/laws/{str(frbr_uri).lstrip('/')}")

    # -- response shaping ---------------------------------------------------

    @staticmethod
    def _iter_results(response: Optional[Dict[str, Any]]):
        for key in ("results", "did_you_mean"):
            for item in (response or {}).get(key) or []:
                if isinstance(item, dict):
                    yield item

    def get_frbr_uri(self, response: Dict[str, Any]) -> List[str]:
        uris: List[str] = []
        for item in self._iter_results(response):
            uri = (item.get("work") or {}).get("frbr_uri")
            if uri and uri not in uris:
                uris.append(uri)
        return uris

    def get_snippet(self, response: Dict[str, Any]) -> List[str]:
        return [
            item["snippet"]
            for item in (response or {}).get("results") or []
            if isinstance(item, dict) and item.get("snippet")
        ]

    def get_metadata_from_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        _, metadatas = self._get_snippets_and_metadata(response)
        return metadatas

    def _get_snippets_and_metadata(
        self, response: Optional[Dict[str, Any]]
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        """Flatten an API response into aligned (snippet, metadata) lists.

        The documented ``/search`` result shape is::

            {"work_id": 142, "snippet": "...", "score": 0.85,
             "matching_pasals": ["89"],
             "best_passage": {"pasal_label": "Pasal 89", "heading": "Pengupahan",
                              "href": "...", "work_href": "..."},
             "work": {"frbr_uri": ..., "title": ..., "type": ...,
                      "status": ..., "year": ..., "number": ...}}

        Note there is no ``metadata`` key — the old code read one, so the pasal
        number that makes a citation useful was thrown away. ``best_passage`` is
        documented as nullable, hence the defensive lookups.
        """
        snippets: List[str] = []
        metadatas: List[Dict[str, Any]] = []

        for item in (response or {}).get("results") or []:
            if not isinstance(item, dict):
                continue
            snippet = item.get("snippet")
            if not snippet or not str(snippet).strip():
                continue

            work = item.get("work") or {}
            passage = item.get("best_passage") or {}
            # Tolerated for forward/backward compatibility: undocumented, but
            # harmless if a future response carries it.
            meta = dict(item.get("metadata") or {})

            matching = item.get("matching_pasals") or []
            article = (
                passage.get("pasal_label")
                or (f"Pasal {matching[0]}" if matching else None)
            )

            meta.update(
                {
                    "frbr_uri": work.get("frbr_uri"),
                    "title": work.get("title"),
                    "type": work.get("type"),
                    "status": work.get("status"),
                    "year": work.get("year"),
                    "number": work.get("number"),
                    "article": article,
                    "heading": passage.get("heading"),
                    # best_passage is null when no live Pasal target can be
                    # proven; work_href is the documented fallback.
                    "source_url": passage.get("href") or passage.get("work_href"),
                    "api_score": item.get("score"),
                    "retrieval_source": "pasal.id",
                }
            )
            snippets.append(str(snippet).strip())
            metadatas.append({k: v for k, v in meta.items() if v is not None})

        return snippets, metadatas
