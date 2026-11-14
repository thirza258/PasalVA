"""Unit tests for OpenRouter Client and LangChain Adapter."""

import json
from unittest.mock import MagicMock, patch
from pydantic import BaseModel
import requests

from services.openrouter_client import (
    DEFAULT_FREE_MODEL,
    OpenRouterChatAdapter,
    OpenRouterClient,
    clean_json_text,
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
