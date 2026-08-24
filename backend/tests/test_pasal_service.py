"""Pasal API client: configuration, response shaping, failure handling."""

from __future__ import annotations

import pytest

from services.pasal_service import PasalAPIError, PasalNotConfigured, PasalService
from tests.fakes import _DEFAULT_PASAL_RESPONSE


class FakeResponse:
    def __init__(self, payload=None, status=200, text="{}"):
        self._payload = payload if payload is not None else {}
        self.status_code = status
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.exceptions.HTTPError(f"{self.status_code}")

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, response=None):
        self.response = response or FakeResponse(_DEFAULT_PASAL_RESPONSE)
        self.requests = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.requests.append({"url": url, "headers": headers, "params": params})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
def configured(monkeypatch):
    from core.config import get_settings

    monkeypatch.setenv("PASAL_API_KEY", "test-key")
    monkeypatch.setenv("PASAL_MIN_REQUEST_INTERVAL", "0")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class TestConfiguration:
    def test_construction_without_a_key_does_not_raise(self):
        """Regression: __init__ raised on a missing key, but the default key was
        the literal 'Secret Key' — truthy, so the guard never fired and every
        request went out with a bogus token."""
        assert PasalService(session=FakeSession()).is_configured() is False

    def test_the_placeholder_key_is_gone(self):
        from core.config import Settings

        assert Settings().PASAL_API_KEY != "Secret Key"

    def test_requests_are_refused_without_a_key(self):
        with pytest.raises(PasalNotConfigured):
            PasalService(session=FakeSession()).search_pasal("hak konsumen")

    def test_configured_service_reports_ready(self, configured):
        assert PasalService(session=FakeSession()).is_configured() is True


class TestRequests:
    def test_search_sends_the_query_and_bearer_token(self, configured):
        session = FakeSession()
        PasalService(session=session).search_pasal("hak konsumen")

        sent = session.requests[0]
        assert sent["url"].endswith("/search")
        assert sent["params"]["q"] == "hak konsumen"
        assert sent["headers"]["Authorization"] == "Bearer test-key"

    def test_optional_params_are_omitted_when_unset(self, configured):
        session = FakeSession()
        PasalService(session=session).search_pasal("q")
        assert set(session.requests[0]["params"]) == {"q"}

    def test_optional_params_are_forwarded_when_set(self, configured):
        session = FakeSession()
        PasalService(session=session).search_pasal("q", type="UU", limit=3)
        assert session.requests[0]["params"] == {"q": "q", "type": "UU", "limit": 3}

    def test_laws_endpoint(self, configured):
        session = FakeSession()
        PasalService(session=session).search_peraturan(type="UU", year=1999)

        assert session.requests[0]["url"].endswith("/laws")
        assert session.requests[0]["params"] == {"type": "UU", "year": 1999}

    def test_detail_endpoint_builds_the_uri(self, configured):
        session = FakeSession()
        PasalService(session=session).search_hukum_detail("/akn/id/act/1999/8")
        assert session.requests[0]["url"].endswith("/laws/akn/id/act/1999/8")

    def test_a_network_error_becomes_a_pasal_error(self, configured):
        import requests

        service = PasalService(session=FakeSession(requests.exceptions.Timeout("slow")))
        with pytest.raises(PasalAPIError, match="failed"):
            service.search_pasal("q")

    def test_an_http_error_becomes_a_pasal_error(self, configured):
        service = PasalService(session=FakeSession(FakeResponse(status=401)))
        with pytest.raises(PasalAPIError):
            service.search_pasal("q")

    def test_non_json_becomes_a_pasal_error(self, configured):
        service = PasalService(session=FakeSession(FakeResponse(ValueError("not json"))))
        with pytest.raises(PasalAPIError, match="non-JSON"):
            service.search_pasal("q")


class TestResponseShaping:
    @pytest.fixture
    def service(self):
        return PasalService(session=FakeSession())

    def test_snippets_and_metadata_stay_aligned(self, service):
        snippets, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert len(snippets) == len(metadatas) == 2

    def test_results_without_a_snippet_are_skipped(self, service):
        snippets, _ = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert all(s.strip() for s in snippets)

    def test_work_fields_are_lifted_into_metadata(self, service):
        _, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert metadatas[1]["title"] == "Undang-Undang Perlindungan Konsumen"
        assert metadatas[1]["year"] == 1999

    def test_missing_metadata_does_not_crash(self, service):
        """Regression: `metadata["frbr_uri"] = ...` raised AttributeError when
        a result carried no metadata key at all."""
        payload = {"results": [{"snippet": "teks", "work": {"title": "UU"}}]}
        snippets, metadatas = service._get_snippets_and_metadata(payload)

        assert snippets == ["teks"]
        assert metadatas[0]["title"] == "UU"

    def test_missing_work_does_not_crash(self, service):
        payload = {"results": [{"snippet": "teks"}]}
        assert service._get_snippets_and_metadata(payload)[0] == ["teks"]

    def test_empty_and_malformed_responses(self, service):
        for payload in ({}, None, {"results": []}, {"results": [None, "junk"]}):
            assert service._get_snippets_and_metadata(payload) == ([], [])

    def test_frbr_uris_include_did_you_mean(self, service):
        uris = service.get_frbr_uri(_DEFAULT_PASAL_RESPONSE)
        assert "/akn/id/act/2008/11" in uris

    def test_frbr_uris_are_deduplicated(self, service):
        payload = {"results": [{"work": {"frbr_uri": "/x"}}, {"work": {"frbr_uri": "/x"}}]}
        assert service.get_frbr_uri(payload) == ["/x"]

    def test_get_metadata_matches_the_internal_shaper(self, service):
        assert service.get_metadata_from_response(_DEFAULT_PASAL_RESPONSE) == (
            service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)[1]
        )


class TestDocumentedResponseShape:
    """The live API has no `metadata` key; citation detail is in `best_passage`."""

    @pytest.fixture
    def service(self):
        return PasalService(session=FakeSession())

    def test_pasal_label_is_captured_from_best_passage(self, service):
        _, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert metadatas[0]["article"] == "Pasal 28D"

    def test_article_falls_back_to_matching_pasals(self, service):
        """best_passage is documented as nullable."""
        _, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert metadatas[1]["article"] == "Pasal 4"

    def test_source_url_is_captured(self, service):
        _, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert metadatas[0]["source_url"] == "/peraturan/uud-1945/pasal-28d"

    def test_null_fields_are_dropped(self, service):
        _, metadatas = service._get_snippets_and_metadata(_DEFAULT_PASAL_RESPONSE)
        assert all(v is not None for v in metadatas[1].values())

    def test_search_limit_is_capped_at_the_documented_maximum(self, configured):
        session = FakeSession()
        PasalService(session=session).search_pasal("q", limit=500)
        assert session.requests[0]["params"]["limit"] == 20
