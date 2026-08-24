"""Corpus fetching from the pasal.id API.

`_articles_from_detail` parses the `/laws/{frbr_uri}` response shape, which is
documented but was never observed against a live token. A wrong field name here
produces an empty corpus silently — the exact failure mode this codebase already
suffered — so it is pinned to the documented shape.
"""

from __future__ import annotations

from seed.fetch_corpus import DEFAULT_TOPICS, RateLimiter, _articles_from_detail, fetch
from tests.fakes import FakePasalService

WORK = {
    "frbr_uri": "/akn/id/act/uu/2003/13",
    "title": "Ketenagakerjaan",
    "type": "UU",
    "number": "13",
    "year": 2003,
    "status": "berlaku",
}

DETAIL = {
    "work": WORK,
    "articles": [
        {"id": 1, "type": "bab", "number": "IV", "heading": "Pengupahan", "content": ""},
        {"id": 2, "type": "pasal", "number": "88", "content": "Setiap pekerja berhak..."},
        {"id": 3, "type": "ayat", "number": "1", "content": "Upah minimum ditetapkan..."},
        {"id": 4, "type": "pasal", "number": "89", "content": "   "},
    ],
}


class TestArticlesFromDetail:
    def test_extracts_one_record_per_article_with_content(self):
        records = _articles_from_detail(DETAIL, WORK)
        assert len(records) == 2

    def test_articles_without_content_are_skipped(self):
        """A `bab` heading and a whitespace-only pasal carry no text."""
        texts = [r["text"] for r in _articles_from_detail(DETAIL, WORK)]
        assert all(t.strip() for t in texts)
        assert "Setiap pekerja berhak..." in texts

    def test_pasal_gets_a_pasal_label(self):
        records = _articles_from_detail(DETAIL, WORK)
        assert records[0]["article"] == "Pasal 88"

    def test_non_pasal_nodes_keep_their_own_type_label(self):
        records = _articles_from_detail(DETAIL, WORK)
        assert records[1]["article"] == "ayat 1"

    def test_work_metadata_is_copied_onto_every_record(self):
        for record in _articles_from_detail(DETAIL, WORK):
            assert record["title"] == "Ketenagakerjaan"
            assert record["year"] == 2003
            assert record["frbr_uri"] == "/akn/id/act/uu/2003/13"

    def test_an_empty_articles_list_yields_nothing(self):
        assert _articles_from_detail({"articles": []}, WORK) == []

    def test_a_missing_articles_key_yields_nothing(self):
        assert _articles_from_detail({}, WORK) == []

    def test_malformed_entries_are_skipped(self):
        detail = {"articles": [None, "junk", {"type": "pasal", "content": "isi"}]}
        assert len(_articles_from_detail(detail, WORK)) == 1

    def test_a_pasal_without_a_number_still_produces_a_record(self):
        detail = {"articles": [{"type": "pasal", "content": "isi tanpa nomor"}]}
        records = _articles_from_detail(detail, WORK)
        assert records[0]["text"] == "isi tanpa nomor"


class TestRateLimiter:
    def test_allows_calls_under_the_limit_without_sleeping(self, monkeypatch):
        slept = []
        monkeypatch.setattr("seed.fetch_corpus.time.sleep", slept.append)

        limiter = RateLimiter(per_minute=5, per_hour=100)
        for _ in range(5):
            limiter.acquire()

        assert slept == []

    def test_sleeps_once_the_per_minute_window_is_full(self, monkeypatch):
        slept = []
        clock = {"now": 1000.0}
        monkeypatch.setattr("seed.fetch_corpus.time.monotonic", lambda: clock["now"])

        def fake_sleep(seconds):
            slept.append(seconds)
            clock["now"] += seconds  # let time actually pass

        monkeypatch.setattr("seed.fetch_corpus.time.sleep", fake_sleep)

        limiter = RateLimiter(per_minute=2, per_hour=100)
        limiter.acquire()
        limiter.acquire()
        limiter.acquire()  # third call must wait for the window to roll

        assert slept
        assert sum(slept) > 0

    def test_old_calls_fall_out_of_the_window(self, monkeypatch):
        slept = []
        clock = {"now": 1000.0}
        monkeypatch.setattr("seed.fetch_corpus.time.monotonic", lambda: clock["now"])
        monkeypatch.setattr("seed.fetch_corpus.time.sleep", slept.append)

        limiter = RateLimiter(per_minute=2, per_hour=100)
        limiter.acquire()
        limiter.acquire()

        clock["now"] += 61  # a minute later the window is clear
        limiter.acquire()

        assert slept == []

    def test_the_hourly_cap_is_enforced_too(self, monkeypatch):
        slept = []
        clock = {"now": 1000.0}
        monkeypatch.setattr("seed.fetch_corpus.time.monotonic", lambda: clock["now"])

        def fake_sleep(seconds):
            slept.append(seconds)
            clock["now"] += seconds

        monkeypatch.setattr("seed.fetch_corpus.time.sleep", fake_sleep)

        limiter = RateLimiter(per_minute=1000, per_hour=3)
        for _ in range(3):
            limiter.acquire()
            clock["now"] += 1
        limiter.acquire()

        assert slept


class TestFetch:
    def test_writes_jsonl_records(self, tmp_path):
        out = tmp_path / "corpus.jsonl"
        count = fetch(["hak konsumen"], out, service=FakePasalService(configured=True))

        assert count == 2
        lines = out.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2

        import json

        record = json.loads(lines[0])
        assert record["text"]
        assert record["title"] == "Undang-Undang Dasar 1945"
        assert record["article"] == "Pasal 28D"

    def test_duplicate_snippets_across_topics_are_collapsed(self, tmp_path):
        out = tmp_path / "corpus.jsonl"
        service = FakePasalService(configured=True)
        count = fetch(["hak konsumen", "perlindungan konsumen"], out, service=service)

        assert len(service.queries) == 2
        assert count == 2  # same canned response both times

    def test_an_api_failure_for_one_topic_does_not_abort_the_run(self, tmp_path):
        out = tmp_path / "corpus.jsonl"
        service = FakePasalService(configured=True, fail=True)

        assert fetch(["a", "b"], out, service=service) == 0
        assert out.exists()

    def test_an_unconfigured_service_exits_with_guidance(self, tmp_path):
        import pytest

        with pytest.raises(SystemExit, match="pasal.id/akun"):
            fetch(["x"], tmp_path / "c.jsonl", service=FakePasalService(configured=False))

    def test_the_output_directory_is_created(self, tmp_path):
        out = tmp_path / "nested" / "dir" / "corpus.jsonl"
        fetch(["hak konsumen"], out, service=FakePasalService(configured=True))
        assert out.exists()

    def test_default_topics_are_indonesian_legal_terms(self):
        assert len(DEFAULT_TOPICS) > 20
        assert "hak konsumen" in DEFAULT_TOPICS
