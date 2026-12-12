"""Unit tests for OpenRouter Client and LangChain Adapter."""

import json
import random
from unittest.mock import MagicMock, patch
from pydantic import BaseModel
import requests

from core.config import get_settings
from services.openrouter_client import (
    DEFAULT_FREE_MODEL,
    FreeModelPool,
    OpenRouterChatAdapter,
    OpenRouterClient,
    _filter_free_models,
    clean_json_text,
    parse_free_models,
)


class SampleSchema(BaseModel):
    name: str = "default"
    number: int = 0


class TestCleanJsonText:
    def test_plain_json(self):
        assert clean_json_text('{"key": "val"}') == '{"key": "val"}'

    def test_markdown_json_block(self):
        raw = '```json\n{"key": "val"}\n```'
        assert clean_json_text(raw) == '{"key": "val"}'

    def test_markdown_no_lang(self):
        raw = '```\n{"key": "val"}\n```'
        assert clean_json_text(raw) == '{"key": "val"}'


class TestOpenRouterClient:
    def test_default_initialization(self):
        client = OpenRouterClient(api_key="")
        assert not client.is_configured
        assert client.default_model == DEFAULT_FREE_MODEL

    def test_mock_completion_when_unconfigured(self):
        client = OpenRouterClient(api_key="")
        messages = [{"role": "user", "content": "Halo, apakah boleh mutasi?"}]
        res = client.chat_completion(messages)
        assert len(res) > 20
        assert "Kesimpulan" in res or "Perusahaan" in res

    def test_structured_generation_mock(self):
        client = OpenRouterClient(api_key="")
        messages = [
            {"role": "user", "content": "Isu hukum intent legal_issues skema json schema"}
        ]
        res = client.generate_structured(messages, SampleSchema)
        assert isinstance(res, SampleSchema)

    @patch("requests.post")
    def test_live_chat_completion_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "Jawaban OpenRouter berhasil."}}]
        }
        mock_post.return_value = mock_resp

        client = OpenRouterClient(api_key="test-key")
        assert client.is_configured
        res = client.chat_completion([{"role": "user", "content": "tes"}])
        assert res == "Jawaban OpenRouter berhasil."
        assert mock_post.called

    @patch("requests.post")
    def test_retry_on_429(self, mock_post):
        # 1st try 429, 2nd try 200
        err_resp = MagicMock()
        err_resp.status_code = 429
        err_resp.text = "Rate limited"

        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": "Selesai setelah retry."}}]
        }
        mock_post.side_effect = [err_resp, ok_resp]

        client = OpenRouterClient(api_key="test-key", max_retries=2)
        with patch("time.sleep", return_value=None):
            res = client.chat_completion([{"role": "user", "content": "tes"}])
        assert res == "Selesai setelah retry."


class TestFreeModelShuffle:
    def test_parse_free_models_keeps_default_first_and_dedupes(self):
        assert parse_free_models("a:free, b:free, a:free", "c:free") == [
            "c:free",
            "a:free",
            "b:free",
        ]

    def test_pool_uses_every_model_once_per_cycle(self):
        pool = FreeModelPool(["m1:free", "m2:free", "m3:free"], rng=random.Random(7))
        first_cycle = [pool.next() for _ in range(3)]
        assert sorted(first_cycle) == ["m1:free", "m2:free", "m3:free"]
        # A new cycle is reshuffled and never starts with the previous pick.
        assert pool.next() != first_cycle[-1]

    @patch("requests.post")
    def test_client_shuffles_models_across_calls(self, mock_post):
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_post.return_value = ok_resp

        client = OpenRouterClient(
            api_key="test-key",
            max_retries=2,
            model_pool=["m1:free", "m2:free", "m3:free"],
            rng=random.Random(3),
        )
        assert client.shuffle_models is True
        for _ in range(3):
            assert client.chat_completion([{"role": "user", "content": "tes"}]) == "ok"

        used = [call.kwargs["json"]["model"] for call in mock_post.call_args_list]
        assert sorted(used) == ["m1:free", "m2:free", "m3:free"]
        assert client.last_call_metadata["model_shuffled"] is True
        assert client.last_call_metadata["model_pool_size"] == 3

    @patch("requests.post")
    def test_429_rotates_to_the_next_free_model(self, mock_post):
        err_resp = MagicMock()
        err_resp.status_code = 429
        err_resp.text = "Rate limited"

        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": "Selesai setelah rotasi."}}]
        }
        mock_post.side_effect = [err_resp, ok_resp]

        client = OpenRouterClient(
            api_key="test-key",
            max_retries=2,
            model_pool=["m1:free", "m2:free"],
            rng=random.Random(1),
        )
        with patch("time.sleep", return_value=None):
            result = client.chat_completion([{"role": "user", "content": "tes"}])

        assert result == "Selesai setelah rotasi."
        used = [call.kwargs["json"]["model"] for call in mock_post.call_args_list]
        assert len(used) == 2
        assert used[0] != used[1]

    @patch("requests.post")
    def test_explicit_role_model_stays_pinned(self, mock_post):
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        mock_post.return_value = ok_resp

        client = OpenRouterClient(api_key="test-key", default_model="pinned:free")
        assert client.shuffle_models is False
        assert client.model_pool is None

        client.chat_completion([{"role": "user", "content": "tes"}])
        assert mock_post.call_args.kwargs["json"]["model"] == "pinned:free"

    def test_fallback_pool_is_available_without_discovery(self):
        client = OpenRouterClient(api_key="test-key", shuffle_models=True)
        assert client.model_pool is not None
        assert client.model_pool_source == "fallback"
        assert len(client.model_pool.models) > 1

    def test_configured_pool_overrides_discovery(self, monkeypatch):
        monkeypatch.setenv("OPENROUTER_FREE_MODELS", "a:free,b:free")
        get_settings.cache_clear()
        client = OpenRouterClient(api_key="test-key")
        assert set(client.model_pool.models) == {"a:free", "b:free"}
        assert client.model_pool_source == "config"

    def test_discovery_filter_keeps_json_capable_text_models(self):
        entries = [
            {
                "id": "good:free",
                "architecture": {"output_modalities": ["text"]},
                "supported_parameters": ["temperature", "max_tokens", "response_format"],
            },
            {
                "id": "no-json:free",
                "architecture": {"output_modalities": ["text"]},
                "supported_parameters": ["temperature", "max_tokens"],
            },
            {
                "id": "image-only:free",
                "architecture": {"output_modalities": ["image"]},
                "supported_parameters": ["temperature", "max_tokens", "response_format"],
            },
            {
                "id": "paid-model",
                "architecture": {"output_modalities": ["text"]},
                "supported_parameters": ["temperature", "max_tokens", "response_format"],
            },
        ]
        assert _filter_free_models(entries) == ["good:free"]


    @patch("requests.post")
    def test_null_content_returns_empty_string(self, mock_post):
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": None}}]
        }
        mock_post.return_value = ok_resp

        client = OpenRouterClient(api_key="test-key", shuffle_models=False)
        assert client.chat_completion([{"role": "user", "content": "tes"}]) == ""


class TestOpenRouterChatAdapter:
    def test_adapter_invoke(self):
        client = OpenRouterClient(api_key="")
        adapter = OpenRouterChatAdapter(client=client)
        resp = adapter.invoke("Apakah boleh memutasi pekerja?")
        assert hasattr(resp, "content")
        assert len(resp.content) > 10
        assert len(adapter.prompts) == 1

    def test_adapter_structured_output(self):
        client = OpenRouterClient(api_key="")
        adapter = OpenRouterChatAdapter(client=client)
        invoker = adapter.with_structured_output(SampleSchema)
        obj = invoker.invoke("Berikan json sample")
        assert isinstance(obj, SampleSchema)
