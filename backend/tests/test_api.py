"""HTTP surface. Heavy dependencies are supplied through dependency_overrides."""

from __future__ import annotations

import base64

import pytest


class TestQueryEndpoint:
    def test_returns_an_answer(self, client, seeded_app_fixture):
        response = client.post("/chat/query", json={"query": "hak konsumen"})

        assert response.status_code == 200
        body = response.json()
        assert body["answer"]
        assert "sources" in body

    def test_blank_query_is_rejected(self, client):
        assert client.post("/chat/query", json={"query": "   "}).status_code == 400

    def test_missing_query_field_is_rejected(self, client):
        assert client.post("/chat/query", json={}).status_code == 422

    def test_empty_string_fails_validation(self, client):
        assert client.post("/chat/query", json={"query": ""}).status_code == 422

    def test_overlong_query_is_rejected(self, client):
        assert client.post("/chat/query", json={"query": "a" * 3000}).status_code == 422

    def test_pipeline_failure_becomes_a_500(self, client, app_pipeline, monkeypatch):
        monkeypatch.setattr(
            app_pipeline,
            "process_query",
            lambda q: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        assert client.post("/chat/query", json={"query": "x"}).status_code == 500


class TestTTSEndpoint:
    def test_returns_wav_audio(self, client, speech_service):
        response = client.post("/chat/tts", json={"text": "Pasal 27 ayat 3"})

        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert response.content == speech_service.wav

    def test_the_text_reaches_the_synthesizer(self, client, speech_service):
        client.post("/chat/tts", json={"text": "halo dunia"})
        assert speech_service.spoken == ["halo dunia"]

    def test_blank_text_is_rejected(self, client):
        assert client.post("/chat/tts", json={"text": "   "}).status_code == 400

    def test_empty_text_fails_validation(self, client):
        assert client.post("/chat/tts", json={"text": ""}).status_code == 422

    def test_unspeakable_text_returns_422_not_a_corrupt_file(self, client, speech_service):
        speech_service.wav = b""
        assert client.post("/chat/tts", json={"text": "..."}).status_code == 422

    def test_synthesis_failure_becomes_a_500(self, client, speech_service):
        speech_service.fail_tts = True
        assert client.post("/chat/tts", json={"text": "halo"}).status_code == 500

    def test_content_length_is_set(self, client):
        """A plain Response lets the browser seek; a StreamingResponse does not."""
        response = client.post("/chat/tts", json={"text": "halo"})
        assert int(response.headers["content-length"]) == len(response.content)


class TestVoiceEndpoint:
    def test_full_round_trip(self, client, seeded_app_fixture, speech_service):
        response = client.post(
            "/chat/voice", files={"audio": ("rec.wav", b"RIFFfakeaudio", "audio/wav")}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["transcript"] == speech_service.transcript
        assert body["response"]

    def test_audio_reaches_the_transcriber_intact(self, client, speech_service):
        client.post("/chat/voice", files={"audio": ("rec.wav", b"RIFFpayload", "audio/wav")})
        assert speech_service.received_audio == [b"RIFFpayload"]

    def test_the_response_is_spoken_back(self, client, seeded_app_fixture, speech_service):
        """Regression: the endpoint invented a random temp filename, never
        synthesized anything into it, then base64'd it only if the file
        existed — so tts_audio_base64 was unconditionally empty."""
        body = client.post(
            "/chat/voice", files={"audio": ("rec.wav", b"RIFFfake", "audio/wav")}
        ).json()

        assert body["tts_audio_base64"]
        assert base64.b64decode(body["tts_audio_base64"]) == speech_service.wav

    def test_a_path_string_is_never_joined_into_bytes(self, client, speech_service):
        """Regression: the route passed a temp-file PATH to a helper annotated
        `bytes`, which yielded the str into b"".join() -> TypeError, so this
        endpoint failed 100% of the time."""
        response = client.post(
            "/chat/voice", files={"audio": ("rec.wav", b"RIFFfake", "audio/wav")}
        )
        assert response.status_code == 200

    def test_empty_upload_is_rejected(self, client):
        response = client.post("/chat/voice", files={"audio": ("rec.wav", b"", "audio/wav")})
        assert response.status_code == 400

    def test_silence_gets_a_friendly_answer_not_an_error(self, client, speech_service):
        speech_service.transcript = "   "
        body = client.post(
            "/chat/voice", files={"audio": ("rec.wav", b"RIFF", "audio/wav")}
        ).json()

        assert body["transcript"] == ""
        assert "Maaf" in body["response"]

    def test_a_tts_failure_still_returns_the_text_answer(
        self, client, seeded_app_fixture, speech_service
    ):
        speech_service.fail_tts = True
        body = client.post(
            "/chat/voice", files={"audio": ("rec.wav", b"RIFF", "audio/wav")}
        ).json()

        assert body["response"]
        assert body["tts_audio_base64"] == ""

    def test_oversized_upload_is_rejected(self, client):
        payload = b"x" * (25 * 1024 * 1024 + 1)
        response = client.post("/chat/voice", files={"audio": ("big.wav", payload, "audio/wav")})
        assert response.status_code == 413

    def test_missing_file_is_rejected(self, client):
        assert client.post("/chat/voice").status_code == 422


class TestHealth:
    def test_liveness_probe_needs_no_pipeline(self, client):
        assert client.get("/health").json()["status"] == "ok"

    def test_readiness_reports_the_vector_store(self, client):
        body = client.get("/chat/health").json()
        assert body["vector_store"] in {"ok", "empty", "unreachable"}


class TestAppWiring:
    def test_cors_is_not_a_credentialed_wildcard(self):
        """allow_origins=["*"] with allow_credentials=True is rejected by
        browsers, so the previous config silently broke the frontend."""
        from server import app

        for middleware in app.user_middleware:
            options = getattr(middleware, "kwargs", {})
            if "allow_origins" in options:
                assert not (
                    "*" in options["allow_origins"] and options.get("allow_credentials")
                )

    def test_the_title_is_this_project(self):
        from server import app

        assert "Pasal" in app.title

    def test_openapi_schema_builds(self, client):
        assert client.get("/openapi.json").status_code == 200


@pytest.fixture
def seeded_app_fixture(app_pipeline):
    from tests.conftest import SAMPLE_DOCS, SAMPLE_METAS

    app_pipeline.retrieval.index_documents(SAMPLE_DOCS, SAMPLE_METAS)
    return app_pipeline
