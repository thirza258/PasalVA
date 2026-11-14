"""Unit tests for Indonesian Legal Knowledge Graph."""

from services.legal_graph import (
    LegalEdge,
    LegalKnowledgeGraph,
    LegalNode,
    NodeType,
    RelationType,
    get_legal_graph,
)


class TestLegalKnowledgeGraph:
    def test_default_graph_seeded(self):
        graph = LegalKnowledgeGraph()
        assert len(graph.nodes) >= 10
        assert "UU_13_2003" in graph.nodes
        assert "UU_6_2023" in graph.nodes
        assert "PP_35_2021" in graph.nodes
        assert "UU_1_2023" in graph.nodes
        assert "KUHP_LAMA" in graph.nodes

    def test_add_node_and_edge(self):
        graph = LegalKnowledgeGraph()
        custom_node = LegalNode(
            id="UU_CUSTOM",
            label="UU Custom No. 99 Tahun 2025",
            type=NodeType.REGULATION,
            status="berlaku",
        )
        graph.add_node(custom_node)
        assert graph.get_node("UU_CUSTOM") is not None

        graph.add_edge("UU_CUSTOM", "UU_13_2003", RelationType.AMENDS, "Amends UU 13")
        neighbors = graph.get_neighbors("UU_CUSTOM")
        assert any(n.id == "UU_13_2003" for n, e in neighbors)

    def test_inverse_relation_bidirectional(self):
        graph = LegalKnowledgeGraph()
        neighbors = graph.get_neighbors("UU_13_2003")
        # UU_6_2023 AMENDS UU_13_2003, so UU_13_2003 has AMENDED_BY neighbor UU_6_2023
        amended_by = [
            n for n, e in neighbors if e.relation == RelationType.AMENDED_BY
        ]
        assert any(n.id == "UU_6_2023" for n in amended_by)

    def test_check_validity_revoked(self):
        graph = LegalKnowledgeGraph()
        res = graph.check_validity_and_amendments("KUHP_LAMA")
        assert res["status"] == "dicabut"
        assert any("DICABUT" in w for w in res["warnings"])

    def test_check_validity_amended(self):
        graph = LegalKnowledgeGraph()
        res = graph.check_validity_and_amendments("UU_13_2003")
        assert res["status"] == "diubah"
        assert len(res["amendments"]) > 0

    def test_expand_evidence_graph(self):
        graph = LegalKnowledgeGraph()
        expansion = graph.expand_evidence_graph(["mutasi", "ketenagakerjaan"])
        assert len(expansion["nodes"]) > 0
        node_ids = [n["id"] for n in expansion["nodes"]]
        assert "UU_13_2003" in node_ids or "PP_35_2021" in node_ids

    def test_export_graph_for_ui(self):
        graph = get_legal_graph()
        exported = graph.export_graph_for_ui()
        assert "nodes" in exported
        assert "edges" in exported
        assert "stats" in exported
        assert exported["stats"]["regulations"] >= 5
