"""Indonesian Legal Knowledge Graph.

Models hierarchical and cross-instrument relationships:
- AMENDS / AMENDED_BY
- REPEALS / REPEALED_BY
- IMPLEMENTS / IMPLEMENTED_BY
- INTERPRETS / INTERPRETED_BY
- REFERENCES / REFERENCED_BY
- SUPERSEDES
- RELATED_TO

Enables query-intent-aware graph expansion, amendment tracking, revocation detection,
and court decision linkage as outlined in LegalGraphRAG.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)


class NodeType(str, Enum):
    REGULATION = "regulation"
    ARTICLE = "article"
    COURT_DECISION = "court_decision"
    LEGAL_CONCEPT = "legal_concept"


class RelationType(str, Enum):
    AMENDS = "AMENDS"
    AMENDED_BY = "AMENDED_BY"
    REPEALS = "REPEALS"
    REPEALED_BY = "REPEALED_BY"
    IMPLEMENTS = "IMPLEMENTS"
    IMPLEMENTED_BY = "IMPLEMENTED_BY"
    INTERPRETS = "INTERPRETS"
    INTERPRETED_BY = "INTERPRETED_BY"
    REFERENCES = "REFERENCES"
    REFERENCED_BY = "REFERENCED_BY"
    SUPERSEDES = "SUPERSEDES"
    RELATED_TO = "RELATED_TO"


INVERSE_RELATIONS: Dict[RelationType, RelationType] = {
    RelationType.AMENDS: RelationType.AMENDED_BY,
    RelationType.AMENDED_BY: RelationType.AMENDS,
    RelationType.REPEALS: RelationType.REPEALED_BY,
    RelationType.REPEALED_BY: RelationType.REPEALS,
    RelationType.IMPLEMENTS: RelationType.IMPLEMENTED_BY,
    RelationType.IMPLEMENTED_BY: RelationType.IMPLEMENTS,
    RelationType.INTERPRETS: RelationType.INTERPRETED_BY,
    RelationType.INTERPRETED_BY: RelationType.INTERPRETS,
    RelationType.REFERENCES: RelationType.REFERENCED_BY,
    RelationType.REFERENCED_BY: RelationType.REFERENCES,
    RelationType.SUPERSEDES: RelationType.SUPERSEDES,
    RelationType.RELATED_TO: RelationType.RELATED_TO,
}


@dataclass
class LegalNode:
    id: str
    label: str
    type: NodeType
    status: str = "berlaku"  # berlaku, diubah, dicabut
    year: Optional[int] = None
    number: Optional[str] = None
    title: str = ""
    effective_date: Optional[str] = None
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "type": self.type.value,
            "status": self.status,
            "year": self.year,
            "number": self.number,
            "title": self.title,
            "effective_date": self.effective_date,
            "properties": self.properties,
        }


@dataclass
class LegalEdge:
    source_id: str
    target_id: str
    relation: RelationType
    description: str = ""
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source_id,
            "target": self.target_id,
            "relation": self.relation.value,
            "description": self.description,
            "properties": self.properties,
        }


class LegalKnowledgeGraph:
    """In-memory & relational graph representing Indonesian legal relationships."""

    def __init__(self):
        self.nodes: Dict[str, LegalNode] = {}
        self.edges: List[LegalEdge] = []
        # Adjacency: node_id -> list of (target_id, relation, description)
        self.adjacency: Dict[str, List[LegalEdge]] = {}
        self._seed_default_graph()

    def add_node(self, node: LegalNode) -> None:
        self.nodes[node.id] = node
        if node.id not in self.adjacency:
            self.adjacency[node.id] = []

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relation: RelationType,
        description: str = "",
        bidirectional: bool = True,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        props = properties or {}
        edge = LegalEdge(source_id, target_id, relation, description, props)
        self.edges.append(edge)
        self.adjacency.setdefault(source_id, []).append(edge)

        if bidirectional and relation in INVERSE_RELATIONS:
            inv_relation = INVERSE_RELATIONS[relation]
            inv_edge = LegalEdge(target_id, source_id, inv_relation, f"Invers dari {relation.value}: {description}", props)
            self.edges.append(inv_edge)
            self.adjacency.setdefault(target_id, []).append(inv_edge)

    def get_node(self, node_id: str) -> Optional[LegalNode]:
        return self.nodes.get(node_id)

    def get_neighbors(self, node_id: str, relations: Optional[Set[RelationType]] = None) -> List[Tuple[LegalNode, LegalEdge]]:
        """Get neighboring nodes and edges for a given node."""
        results = []
        for edge in self.adjacency.get(node_id, []):
            if relations is None or edge.relation in relations:
                target_node = self.nodes.get(edge.target_id)
                if target_node:
                    results.append((target_node, edge))
        return results

    def check_validity_and_amendments(self, node_id: str) -> Dict[str, Any]:
        """Check if a provision/law is amended, revoked, or has implementing regulations."""
        node = self.get_node(node_id)
        if not node:
            return {"status": "unknown", "warnings": [], "amendments": [], "implementing": []}

        warnings = []
        amendments = []
        implementing = []
        court_decisions = []

        if node.status == "dicabut":
            warnings.append(f"Peraturan '{node.label}' berstatus DICABUT dan tidak lagi berlaku.")
        elif node.status == "diubah":
            warnings.append(f"Peraturan '{node.label}' telah DIUBAH oleh peraturan yang lebih baru.")

        for target_node, edge in self.get_neighbors(node_id):
            if edge.relation in (RelationType.AMENDED_BY, RelationType.REPEALED_BY):
                warnings.append(f"{node.label} {edge.relation.value} {target_node.label} ({edge.description})")
                amendments.append(target_node.to_dict())
            elif edge.relation == RelationType.IMPLEMENTED_BY:
                implementing.append(target_node.to_dict())
            elif edge.relation == RelationType.INTERPRETED_BY:
                court_decisions.append(target_node.to_dict())

        return {
            "node": node.to_dict(),
            "status": node.status,
            "warnings": warnings,
            "amendments": amendments,
            "implementing": implementing,
            "court_decisions": court_decisions,
        }

    def expand_evidence_graph(self, matched_terms: List[str]) -> Dict[str, Any]:
        """Expand search terms/citations into related graph entities (amendments, PP, precedents)."""
        visited_nodes: Dict[str, Dict[str, Any]] = {}
        relevant_edges: List[Dict[str, Any]] = []
        warnings: List[str] = []

        term_lower_list = [t.lower() for t in matched_terms if t]

        # Match graph nodes
        seed_nodes = []
        for node_id, node in self.nodes.items():
            label_lower = node.label.lower()
            title_lower = node.title.lower()
            if any(t in label_lower or t in title_lower or t in node_id.lower() for t in term_lower_list):
                seed_nodes.append(node)

        for s_node in seed_nodes:
            visited_nodes[s_node.id] = s_node.to_dict()
            validity = self.check_validity_and_amendments(s_node.id)
            warnings.extend(validity.get("warnings", []))

            # 1-hop traversal
            for neighbor, edge in self.get_neighbors(s_node.id):
                visited_nodes[neighbor.id] = neighbor.to_dict()
                relevant_edges.append(edge.to_dict())

        return {
            "nodes": list(visited_nodes.values()),
            "edges": relevant_edges,
            "warnings": list(set(warnings)),
        }

    def export_graph_for_ui(self) -> Dict[str, Any]:
        """Return nodes and edges ready for frontend graph visualization."""
        return {
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges if e.relation not in (
                RelationType.AMENDED_BY, RelationType.REPEALED_BY, RelationType.IMPLEMENTED_BY, RelationType.INTERPRETED_BY, RelationType.REFERENCED_BY
            )],  # export primary directed edges
            "stats": {
                "total_nodes": len(self.nodes),
                "total_edges": len(self.edges),
                "regulations": sum(1 for n in self.nodes.values() if n.type == NodeType.REGULATION),
                "articles": sum(1 for n in self.nodes.values() if n.type == NodeType.ARTICLE),
                "court_decisions": sum(1 for n in self.nodes.values() if n.type == NodeType.COURT_DECISION),
                "concepts": sum(1 for n in self.nodes.values() if n.type == NodeType.LEGAL_CONCEPT),
            }
        }

    def _seed_default_graph(self) -> None:
        """Seed authoritative Indonesian legal graph with key regulations and precedents."""
        # 1. Ketenagakerjaan (Employment Law Cluster)
        self.add_node(LegalNode(
            id="UU_13_2003",
            label="UU No. 13 Tahun 2003",
            type=NodeType.REGULATION,
            status="diubah",
            year=2003,
            number="13",
            title="Undang-Undang tentang Ketenagakerjaan",
            effective_date="2003-03-25",
            properties={"jurisdiction": "Indonesia", "domain": "employment_law"}
        ))
        self.add_node(LegalNode(
            id="UU_6_2023",
            label="UU No. 6 Tahun 2023",
            type=NodeType.REGULATION,
            status="berlaku",
            year=2023,
            number="6",
            title="UU Penetapan Perppu No. 2 Tahun 2022 tentang Cipta Kerja menjadi UU (Klaster Ketenagakerjaan)",
            effective_date="2023-03-31",
            properties={"jurisdiction": "Indonesia", "domain": "employment_law", "scope": "Cipta Kerja"}
        ))
        self.add_node(LegalNode(
            id="PP_35_2021",
            label="PP No. 35 Tahun 2021",
            type=NodeType.REGULATION,
            status="berlaku",
            year=2021,
            number="35",
            title="Peraturan Pemerintah tentang PKWT, Alih Daya, Waktu Kerja dan Istirahat, dan PHK",
            effective_date="2021-02-02",
            properties={"jurisdiction": "Indonesia", "domain": "employment_law"}
        ))
        self.add_node(LegalNode(
            id="PP_36_2021",
            label="PP No. 36 Tahun 2021",
            type=NodeType.REGULATION,
            status="diubah",
            year=2021,
            number="36",
            title="Peraturan Pemerintah tentang Pengupahan",
            effective_date="2021-02-02",
            properties={"jurisdiction": "Indonesia", "domain": "employment_law"}
        ))
        self.add_node(LegalNode(
            id="PUTUSAN_MA_123_2021",
            label="Putusan MA No. 123 K/Pdt.Sus-PHI/2021",
            type=NodeType.COURT_DECISION,
            status="berlaku",
            year=2021,
            number="123 K/Pdt.Sus-PHI/2021",
            title="Putusan Mahkamah Agung RI terkait Perselisihan Mutasi dan PHK Pekerja",
            effective_date="2021-06-15",
            properties={"court": "Mahkamah Agung", "domain": "employment_law"}
        ))

        # Ketenagakerjaan Edges
        self.add_edge("UU_6_2023", "UU_13_2003", RelationType.AMENDS, "Mengubah pasal-pasal ketenagakerjaan termasuk Pasal 151, 154A, 156 UU 13/2003")
        self.add_edge("PP_35_2021", "UU_13_2003", RelationType.IMPLEMENTS, "Peraturan Pelaksana klaster ketenagakerjaan mengenai PHK, PKWT, dan Pesangon")
        self.add_edge("PP_35_2021", "UU_6_2023", RelationType.IMPLEMENTS, "Peraturan Pelaksana teknis UU Cipta Kerja")
        self.add_edge("PP_36_2021", "UU_6_2023", RelationType.IMPLEMENTS, "Peraturan Pelaksana pengupahan")
        self.add_edge("PUTUSAN_MA_123_2021", "PP_35_2021", RelationType.INTERPRETS, "Menafsirkan penolakan mutasi luar kota: harus didasari alasan objektif dan peringatan tertulis bertahap")

        # Specific Articles
        self.add_node(LegalNode(
            id="PP_35_2021:Pasal_36",
            label="PP 35/2021 Pasal 36",
            type=NodeType.ARTICLE,
            status="berlaku",
            year=2021,
            title="Alasan-alasan sah terjadinya Pemutusan Hubungan Kerja (PHK)",
            properties={"article": "Pasal 36", "parent": "PP_35_2021"}
        ))
        self.add_node(LegalNode(
            id="UU_13_2003:Pasal_151",
            label="UU 13/2003 jo UU 6/2023 Pasal 151",
            type=NodeType.ARTICLE,
            status="berlaku",
            year=2023,
            title="Kewajiban mengupayakan pencegahan PHK dan perundingan bipartit",
            properties={"article": "Pasal 151", "parent": "UU_13_2003"}
        ))
        self.add_edge("PP_35_2021", "PP_35_2021:Pasal_36", RelationType.REFERENCES, "Memuat ketentuan Pasal 36 alasan PHK")
        self.add_edge("PUTUSAN_MA_123_2021", "PP_35_2021:Pasal_36", RelationType.INTERPRETS, "Menafsirkan huruf k (pelanggaran disiplin/perjanjian kerja) dalam kasus penolakan mutasi")

        # 2. Hukum Pidana (Criminal Law Cluster: KUHP Lama vs KUHP Baru)
        self.add_node(LegalNode(
            id="KUHP_LAMA",
            label="Kitab Undang-Undang Hukum Pidana (WvS / UU 1/1946)",
            type=NodeType.REGULATION,
            status="dicabut",
            year=1946,
            number="1",
            title="Kitab Undang-Undang Hukum Pidana (KUHP Kolonial/Lama)",
            effective_date="1946-02-26",
            properties={"jurisdiction": "Indonesia", "domain": "criminal_law", "sunset_date": "2026-01-02"}
        ))
        self.add_node(LegalNode(
            id="UU_1_2023",
            label="UU No. 1 Tahun 2023 (KUHP Nasional Baru)",
            type=NodeType.REGULATION,
            status="berlaku",
            year=2023,
            number="1",
            title="Kitab Undang-Undang Hukum Pidana Nasional",
            effective_date="2026-01-02",
            properties={"jurisdiction": "Indonesia", "domain": "criminal_law"}
        ))
        self.add_edge("UU_1_2023", "KUHP_LAMA", RelationType.REPEALS, "Mencabut dan menggantikan KUHP lama (Wetboek van Strafrecht) efektif mulai 2 Januari 2026")

        # 3. Hukum ITE (Electronic Information and Transactions)
        self.add_node(LegalNode(
            id="UU_11_2008",
            label="UU No. 11 Tahun 2008 tentang ITE",
            type=NodeType.REGULATION,
            status="diubah",
            year=2008,
            number="11",
            title="Undang-Undang tentang Informasi dan Transaksi Elektronik",
            effective_date="2008-04-21",
            properties={"domain": "cyber_law"}
        ))
        self.add_node(LegalNode(
            id="UU_19_2016",
            label="UU No. 19 Tahun 2016 (Perubahan Pertama UU ITE)",
            type=NodeType.REGULATION,
            status="diubah",
            year=2016,
            number="19",
            title="Perubahan atas UU No. 11 Tahun 2008 tentang ITE",
            effective_date="2016-11-25",
            properties={"domain": "cyber_law"}
        ))
        self.add_node(LegalNode(
            id="UU_1_2024",
            label="UU No. 1 Tahun 2024 (Perubahan Kedua UU ITE)",
            type=NodeType.REGULATION,
            status="berlaku",
            year=2024,
            number="1",
            title="Perubahan Kedua atas UU No. 11 Tahun 2008 tentang ITE",
            effective_date="2024-01-04",
            properties={"domain": "cyber_law"}
        ))
        self.add_edge("UU_19_2016", "UU_11_2008", RelationType.AMENDS, "Perubahan pertama pasal-pasal penghinaan dan delik aduan")
        self.add_edge("UU_1_2024", "UU_19_2016", RelationType.AMENDS, "Perubahan kedua pasal 27 ayat 3 menjadi pasal 27A dan penegasan pengecualian kritik publik")
        self.add_edge("UU_1_2024", "UU_11_2008", RelationType.AMENDS, "Merevisi pasal 27, 28, dan menambahkan pasal pelindungan anak")

        # 4. Perlindungan Konsumen
        self.add_node(LegalNode(
            id="UU_8_1999",
            label="UU No. 8 Tahun 1999 tentang Perlindungan Konsumen",
            type=NodeType.REGULATION,
            status="berlaku",
            year=1999,
            number="8",
            title="Undang-Undang tentang Perlindungan Konsumen",
            effective_date="1999-04-20",
            properties={"domain": "consumer_protection"}
        ))

        # 5. Constitutional Court Precedent
        self.add_node(LegalNode(
            id="PUTUSAN_MK_91_2020",
            label="Putusan MK No. 91/PUU-XVIII/2020",
            type=NodeType.COURT_DECISION,
            status="berlaku",
            year=2020,
            number="91/PUU-XVIII/2020",
            title="Uji Formil Undang-Undang Cipta Kerja",
            effective_date="2021-11-25",
            properties={"court": "Mahkamah Konstitusi", "domain": "constitutional_law"}
        ))
        self.add_edge("PUTUSAN_MK_91_2020", "UU_6_2023", RelationType.INTERPRETS, "Latar belakang lahirnya Perppu No. 2/2022 yang disahkan menjadi UU No. 6/2023")

        # 6. Key Legal Concepts
        concepts = [
            ("CONCEPT_MUTASI", "Mutasi Karyawan", "Kewenangan memindahkan lokasi atau jabatan pekerja"),
            ("CONCEPT_PHK", "Pemutusan Hubungan Kerja (PHK)", "Pengakhiran hubungan kerja karena suatu hal tertentu"),
            ("CONCEPT_PESANGON", "Uang Pesangon & Kompensasi", "Kompensasi finansial wajib atas pengakhiran hubungan kerja"),
            ("CONCEPT_PENCEMARAN", "Pencemaran Nama Baik & Fitnah", "Delik pidana menyerang kehormatan seseorang di muka umum atau elektronik"),
            ("CONCEPT_KLAUSULA_BAKU", "Klausula Baku Eksonerasi", "Syarat sepihak dalam perjanjian yang mengalihkan tanggung jawab pelaku usaha"),
        ]
        for c_id, c_label, c_desc in concepts:
            self.add_node(LegalNode(
                id=c_id,
                label=c_label,
                type=NodeType.LEGAL_CONCEPT,
                status="berlaku",
                title=c_desc,
            ))

        self.add_edge("CONCEPT_MUTASI", "UU_13_2003", RelationType.RELATED_TO, "Diatur dalam perjanjian kerja dan UU Ketenagakerjaan")
        self.add_edge("CONCEPT_MUTASI", "PP_35_2021", RelationType.RELATED_TO, "Penolakan mutasi berhubungan dengan Pasal 36 PP 35/2021")
        self.add_edge("CONCEPT_PHK", "PP_35_2021", RelationType.RELATED_TO, "Prosedur dan alasan PHK diatur terperinci")
        self.add_edge("CONCEPT_PENCEMARAN", "UU_1_2024", RelationType.RELATED_TO, "Pasal 27A UU ITE")
        self.add_edge("CONCEPT_PENCEMARAN", "UU_1_2023", RelationType.RELATED_TO, "Pasal 433 & 434 KUHP Baru")
        self.add_edge("CONCEPT_KLAUSULA_BAKU", "UU_8_1999", RelationType.RELATED_TO, "Pasal 18 UU Perlindungan Konsumen melarang klausula eksonerasi")


# Global singleton graph instance
_global_graph: Optional[LegalKnowledgeGraph] = None


def get_legal_graph() -> LegalKnowledgeGraph:
    global _global_graph
    if _global_graph is None:
        _global_graph = LegalKnowledgeGraph()
    return _global_graph
