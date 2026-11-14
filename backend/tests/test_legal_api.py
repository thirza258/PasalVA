"""Unit tests for Legal Intelligence FastAPI routes."""

import pytest
from fastapi.testclient import TestClient

from server import app

client = TestClient(app)


def test_legal_graph_endpoint():
    resp = client.get("/legal/graph")
    assert resp.status_code == 200
    data = resp.json()
    assert "nodes" in data
    assert "edges" in data
    assert "stats" in data
    assert data["stats"]["total_nodes"] > 5


def test_legal_documents_endpoint():
    resp = client.get("/legal/documents")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_provisions" in data
    assert "documents" in data
    assert data["total_provisions"] > 0


def test_legal_plan_endpoint():
    resp = client.post("/legal/plan", json={"query": "Apakah sah PHK mutasi karyawan?"})
    assert resp.status_code == 200
    data = resp.json()
    assert "query_analysis" in data
    assert "research_plan" in data
    assert len(data["research_plan"]["tasks"]) > 0


def test_legal_analyze_endpoint():
    payload = {
        "query": "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?",
        "as_of_date": "2026-11-14",
    }
    resp = client.post("/legal/analyze", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "answer" in data
    assert "verification" in data
    assert "traces" in data
    assert len(data["traces"]) == 5


def test_legal_compliance_endpoint():
    payload = {
        "scenario_text": "Perusahaan memecat buruh tanpa surat peringatan dan tanpa pesangon karena menolak pindah ke pelosok."
    }
    resp = client.post("/legal/compliance", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "compliance_opinion" in data
    assert "verification" in data


def test_benchmark_run_endpoint():
    # Run only 1 sample for fast API test
    resp = client.post("/legal/benchmark/run", json={"max_samples": 1})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_samples"] == 1
    assert "metrics" in data
