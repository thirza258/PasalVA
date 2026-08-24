"""Corpus loading and chunking — the ingest path that had no working data file."""

from __future__ import annotations

import json

import pytest

from seed.inject_data import (
    DEFAULT_SOURCE,
    chunk_records,
    ingest,
    load_records,
    main,
)


class TestBundledCorpus:
    def test_the_sample_corpus_is_committed(self):
        """Regression: seed/data/regulation.csv was gitignored and absent, so a
        fresh clone had no data path that worked at all."""
        assert DEFAULT_SOURCE.exists()

    def test_it_loads(self):
        records = load_records(DEFAULT_SOURCE)
        assert len(records) > 20

    def test_every_record_carries_citable_metadata(self):
        for record in load_records(DEFAULT_SOURCE):
            assert record["text"].strip()
            assert record["title"]
            assert record["article"]

    def test_it_chunks_into_a_searchable_corpus(self):
        documents, metadatas = chunk_records(load_records(DEFAULT_SOURCE), 800, 150)

        assert len(documents) == len(metadatas)
        assert len(documents) >= 30
        assert all(m.get("title") for m in metadatas)


class TestLoadRecords:
    def test_csv(self, tmp_path):
        path = tmp_path / "c.csv"
        path.write_text("title,text\nUU A,isi pertama\n", encoding="utf-8")
        assert load_records(path) == [{"text": "isi pertama", "title": "UU A"}]

    def test_jsonl(self, tmp_path):
        path = tmp_path / "c.jsonl"
        path.write_text(json.dumps({"text": "isi", "title": "UU A"}) + "\n", encoding="utf-8")
        assert load_records(path)[0]["title"] == "UU A"

    def test_json_array(self, tmp_path):
        path = tmp_path / "c.json"
        path.write_text(json.dumps([{"text": "isi"}]), encoding="utf-8")
        assert load_records(path)[0]["text"] == "isi"

    @pytest.mark.parametrize("column", ["text", "content", "concatenated", "isi", "body"])
    def test_alternative_text_column_names(self, tmp_path, column):
        path = tmp_path / "c.csv"
        path.write_text(f"{column}\nisi dokumen\n", encoding="utf-8")
        assert load_records(path)[0]["text"] == "isi dokumen"

    def test_blank_rows_are_skipped(self, tmp_path):
        path = tmp_path / "c.csv"
        path.write_text("text\nisi\n\n   \n", encoding="utf-8")
        assert len(load_records(path)) == 1

    def test_a_missing_file_says_which_one(self, tmp_path):
        with pytest.raises(FileNotFoundError, match="corpus not found"):
            load_records(tmp_path / "nope.csv")

    def test_a_file_with_no_text_column_is_an_error(self, tmp_path):
        path = tmp_path / "c.csv"
        path.write_text("judul\nsatu\n", encoding="utf-8")
        with pytest.raises(ValueError, match="no usable rows"):
            load_records(path)

    def test_a_utf8_bom_does_not_break_the_header(self, tmp_path):
        """Excel writes a BOM; without utf-8-sig the first column name becomes
        '\\ufefftext' and nothing matches."""
        path = tmp_path / "c.csv"
        path.write_bytes("text\nisi dokumen\n".encode("utf-8-sig"))
        assert load_records(path)[0]["text"] == "isi dokumen"


class TestChunking:
    def test_metadata_is_copied_onto_every_chunk(self):
        records = [{"text": "kalimat panjang. " * 200, "title": "UU A", "year": 1999}]
        documents, metadatas = chunk_records(records, 200, 50)

        assert len(documents) > 1
        assert all(m["title"] == "UU A" for m in metadatas)
        assert all(m["year"] == 1999 for m in metadatas)

    def test_chunk_position_is_recorded(self):
        text = " ".join(f"Ketentuan nomor {i} berlaku bagi setiap orang." for i in range(60))
        _, metadatas = chunk_records([{"text": text}], 200, 50)

        assert len(metadatas) > 1
        assert [m["chunk_index"] for m in metadatas] == list(range(len(metadatas)))

    def test_chunk_index_keeps_the_original_position_after_dedup(self):
        """Gaps are intentional: the index says where the chunk came from in the
        source document, not where it landed in the output."""
        _, metadatas = chunk_records([{"text": "kata " * 500}], 200, 50)
        indices = [m["chunk_index"] for m in metadatas]

        assert indices == sorted(indices)
        assert indices[0] == 0

    def test_identical_chunks_are_deduplicated(self):
        records = [{"text": "isi yang sama persis dan cukup panjang untuk disimpan"}] * 3
        documents, _ = chunk_records(records, 800, 100)
        assert len(documents) == 1

    def test_tiny_fragments_are_dropped(self):
        assert chunk_records([{"text": "ya"}], 800, 100) == ([], [])

    def test_whitespace_is_normalised(self):
        documents, _ = chunk_records(
            [{"text": "baris\n\npertama   yang cukup panjang untuk lolos filter"}], 800, 100
        )
        assert "\n" not in documents[0]

    def test_short_text_survives_as_one_chunk(self):
        documents, _ = chunk_records(
            [{"text": "Pasal ini cukup panjang untuk lolos ambang batas minimum."}], 800, 100
        )
        assert len(documents) == 1


class TestCli:
    def test_dry_run_writes_nothing(self, caplog):
        assert main(["--dry-run"]) == 0

    def test_a_missing_source_exits_nonzero(self, tmp_path):
        assert main(["--source", str(tmp_path / "nope.csv"), "--dry-run"]) == 2

    def test_dry_run_reports_the_chunk_count(self):
        count = ingest(DEFAULT_SOURCE, dry_run=True)
        assert count > 0
