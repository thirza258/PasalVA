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
import re
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Protocol, Set, Tuple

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


class GraphStorage(Protocol):
    """Persistence seam kept deliberately small.

    The in-memory engine remains the default. A persistent graph database can
    implement these three methods later without changing retrieval code.
    """

    def load(self) -> Dict[str, Any]: ...

    def save(self, payload: Dict[str, Any]) -> None: ...

    def backend(self) -> str: ...


class InMemoryGraphStorage:
    """Default storage: an in-process graph assembled from verified inputs."""

    def __init__(self) -> None:
        self._payload: Dict[str, Any] = {"nodes": [], "edges": []}

    def load(self) -> Dict[str, Any]:
        return {"nodes": list(self._payload.get("nodes", [])), "edges": list(self._payload.get("edges", []))}

    def save(self, payload: Dict[str, Any]) -> None:
        self._payload = {
            "nodes": list(payload.get("nodes", [])),
            "edges": list(payload.get("edges", [])),
        }

    def backend(self) -> str:
        return "memory"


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
    # Provenance is first-class so an AI-inferred edge can never masquerade as
    # a verified statutory fact.
    original_source: str = ""
    supporting_excerpt: str = ""
    effective_date: Optional[str] = None
    extraction_method: str = "seed"
    verification_status: str = "unverified"  # verified, unverified, inferred

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source_id,
            "target": self.target_id,
            "relation": self.relation.value,
            "description": self.description,
            "properties": self.properties,
            "original_source": self.original_source,
            "supporting_excerpt": self.supporting_excerpt,
            "effective_date": self.effective_date,
            "extraction_method": self.extraction_method,
            "verification_status": self.verification_status,
            "data_origin": self.properties.get("data_origin", "seed"),
        }


class LegalKnowledgeGraph:
    """In-memory & relational graph representing Indonesian legal relationships."""

    def __init__(self, storage: Optional[GraphStorage] = None):
        self.nodes: Dict[str, LegalNode] = {}
        self.edges: List[LegalEdge] = []
        # Adjacency: node_id -> list of (target_id, relation, description)
        self.adjacency: Dict[str, List[LegalEdge]] = {}
        self.storage = storage or InMemoryGraphStorage()
        self._lock = threading.RLock()
        self._seed_default_graph()
        self._mark_demonstration_data()

    def add_node(self, node: LegalNode) -> None:
        with self._lock:
            self.nodes[node.id] = node
            if node.id not in self.adjacency:
                self.adjacency[node.id] = []

    def snapshot_nodes(self) -> List[LegalNode]:
        with self._lock:
            return list(self.nodes.values())

    def snapshot_items(self) -> List[Tuple[str, LegalNode]]:
        with self._lock:
            return list(self.nodes.items())

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relation: RelationType,
        description: str = "",
        bidirectional: bool = True,
        properties: Optional[Dict[str, Any]] = None,
        *,
        original_source: str = "",
        supporting_excerpt: str = "",
        effective_date: Optional[str] = None,
        extraction_method: str = "seed",
        verification_status: str = "unverified",
    ) -> None:
        props = properties or {}
        with self._lock:
            return self._add_edge_locked(
                source_id, target_id, relation, description, bidirectional, props,
                original_source, supporting_excerpt, effective_date,
                extraction_method, verification_status,
            )

    def _add_edge_locked(
        self,
        source_id: str,
        target_id: str,
        relation: RelationType,
        description: str,
        bidirectional: bool,
        props: Dict[str, Any],
        original_source: str,
        supporting_excerpt: str,
        effective_date: Optional[str],
        extraction_method: str,
        verification_status: str,
    ) -> None:
        edge = LegalEdge(
            source_id,
            target_id,
            relation,
            description,
            props,
            original_source=original_source,
            supporting_excerpt=supporting_excerpt,
            effective_date=effective_date,
            extraction_method=extraction_method,
            verification_status=verification_status,
        )
        self.edges.append(edge)
        self.adjacency.setdefault(source_id, []).append(edge)

        if bidirectional and relation in INVERSE_RELATIONS:
            inv_relation = INVERSE_RELATIONS[relation]
            inv_edge = LegalEdge(
                target_id,
                source_id,
                inv_relation,
                f"Invers dari {relation.value}: {description}",
                props,
                original_source=original_source,
                supporting_excerpt=supporting_excerpt,
                effective_date=effective_date,
                extraction_method=f"inverse:{extraction_method}",
                verification_status=verification_status,
            )
            self.edges.append(inv_edge)
            self.adjacency.setdefault(target_id, []).append(inv_edge)
        self._persist()

    def _mark_demonstration_data(self) -> None:
        """Bundled seed nodes must be distinguishable from verified ingestion."""
        for node in self.snapshot_nodes():
            node.properties.setdefault("data_origin", "demonstration")
            node.properties.setdefault("verified", False)
            node.properties.setdefault("provenance", "demonstration seed")
            if node.type == NodeType.REGULATION:
                inferred = next(
                    (
                        prefix
                        for prefix in ("UUD", "UU", "PP", "PERPRES", "PERMEN", "PUTUSAN")
                        if node.label.upper().startswith(prefix)
                    ),
                    "",
                )
                if inferred:
                    node.properties.setdefault("regulation_type", inferred)
        for edge in self.edges:
            edge.properties.setdefault("data_origin", "demonstration")
            if edge.extraction_method == "seed":
                edge.verification_status = "demonstration"
                edge.original_source = edge.original_source or "demonstration seed"
                edge.supporting_excerpt = (
                    edge.supporting_excerpt or edge.description
                )

    def _persist(self) -> None:
        try:
            self.storage.save(self.export_graph_for_ui())
        except Exception as exc:  # persistence must not break retrieval
            logger.warning("graph persistence skipped: %s", exc)

    def add_verified_relationship(
        self,
        source_id: str,
        target_id: str,
        relation: RelationType,
        *,
        original_source: str,
        supporting_excerpt: str,
        effective_date: Optional[str] = None,
        extraction_method: str = "official_metadata",
    ) -> Optional[LegalEdge]:
        """Add an edge only when both endpoints and provenance are present."""
        if not self.nodes.get(source_id) or not self.nodes.get(target_id):
            logger.warning("refusing edge with missing endpoint: %s -> %s", source_id, target_id)
            return None
        if not original_source or not supporting_excerpt:
            logger.warning("refusing unprovenanced edge: %s -> %s", source_id, target_id)
            return None
        self.add_edge(
            source_id,
            target_id,
            relation,
            supporting_excerpt[:240],
            properties={"data_origin": "verified"},
            original_source=original_source,
            supporting_excerpt=supporting_excerpt,
            effective_date=effective_date,
            extraction_method=extraction_method,
            verification_status="verified",
        )
        return self.edges[-1]

    # -- graph queries ------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        relation_types: Optional[Set[RelationType]] = None,
        regulation_type: Optional[str] = None,
        domain: Optional[str] = None,
    ) -> List[LegalNode]:
        terms = [t for t in query.lower().split() if len(t) > 2]
        results: List[LegalNode] = []
        for node in self.snapshot_nodes():
            haystack = f"{node.id} {node.label} {node.title}".lower()
            if terms and not any(term in haystack for term in terms):
                continue
            if regulation_type:
                node_regulation_type = str(
                    node.properties.get("regulation_type", "")
                ).upper()
                if node_regulation_type != regulation_type.upper():
                    continue
            if domain and node.properties.get("domain") != domain:
                continue
            results.append(node)
        if relation_types:
            allowed = {
                node_id
                for node_id, edges in self.adjacency.items()
                if any(edge.relation in relation_types for edge in edges)
            }
            results = [node for node in results if node.id in allowed]
        return results

    def shortest_path(self, source_id: str, target_id: str) -> Optional[Dict[str, Any]]:
        """BFS over outgoing primary edges; returns nodes and edge provenance."""
        if source_id not in self.nodes or target_id not in self.nodes:
            return None
        queue: List[str] = [source_id]
        parents: Dict[str, Tuple[str, LegalEdge]] = {}
        visited = {source_id}
        while queue:
            current = queue.pop(0)
            if current == target_id:
                path_nodes = [target_id]
                path_edges: List[LegalEdge] = []
                while current != source_id:
                    parent, edge = parents[current]
                    path_edges.append(edge)
                    path_nodes.append(parent)
                    current = parent
                path_nodes.reverse()
                path_edges.reverse()
                return {
                    "source": source_id,
                    "target": target_id,
                    "nodes": [self.nodes[n].to_dict() for n in path_nodes],
                    "edges": [e.to_dict() for e in path_edges],
                    "length": len(path_edges),
                }
            for edge in self.adjacency.get(current, []):
                if edge.target_id not in visited:
                    visited.add(edge.target_id)
                    parents[edge.target_id] = (current, edge)
                    queue.append(edge.target_id)
        return None

    def amendment_chain(self, node_id: str) -> Dict[str, Any]:
        """Walk AMENDED_BY/REPEALED_BY edges to reconstruct the current state."""
        chain: List[Dict[str, Any]] = []
        current = node_id
        visited: Set[str] = set()
        has_cycle = False
        while current not in visited:
            visited.add(current)
            node = self.get_node(current)
            if node is None:
                break
            chain.append(node.to_dict())
            successors = [
                edge
                for edge in self.adjacency.get(current, [])
                if edge.relation in (RelationType.AMENDED_BY, RelationType.REPEALED_BY)
            ]
            if not successors:
                break
            successors.sort(
                key=lambda e: (
                    self.nodes[e.target_id].effective_date or ""
                    if e.target_id in self.nodes
                    else ""
                )
            )
            next_id = successors[-1].target_id
            if next_id in visited:
                has_cycle = True
                break
            current = next_id
        return {
            "start": node_id,
            "current_state": chain[-1] if chain else None,
            "chain": chain,
            "has_cycle": has_cycle,
            "complete": len(chain) > 1,
        }

    def validate(self) -> Dict[str, Any]:
        """Consistency checks required before a graph is treated as trusted."""
        errors: List[Dict[str, Any]] = []
        seen: Set[Tuple[str, str, str]] = set()
        for edge in self.edges:
            key = (edge.source_id, edge.target_id, edge.relation.value)
            if key in seen:
                errors.append({"type": "duplicate_edge", "edge": edge.to_dict()})
            seen.add(key)
            if edge.source_id not in self.nodes:
                errors.append({"type": "missing_source", "edge": edge.to_dict()})
            if edge.target_id not in self.nodes:
                errors.append({"type": "missing_target", "edge": edge.to_dict()})
            if not edge.original_source and edge.verification_status == "verified":
                errors.append({"type": "missing_provenance", "edge": edge.to_dict()})
            if not isinstance(edge.relation, RelationType):
                errors.append({"type": "invalid_relation", "edge": edge.to_dict()})
        cycles = []
        for node_id, _ in self.snapshot_items():
            chain = self.amendment_chain(node_id)
            if chain.get("has_cycle"):
                cycles.append(node_id)
        for node in self.snapshot_nodes():
            if node.status == "dicabut":
                has_revocation = any(
                    edge.relation == RelationType.REPEALED_BY
                    for edge in self.adjacency.get(node.id, [])
                )
                # A demonstration node may legitimately be marked revoked
                # without a linked repeal edge; surface it as a warning.
                if not has_revocation:
                    errors.append(
                        {
                            "type": "revoked_without_repeal",
                            "severity": "warning",
                            "node": node.id,
                        }
                    )
        return {
            "valid": not [e for e in errors if e.get("severity") != "warning"],
            "errors": errors,
            "cycles": cycles,
            "checked_nodes": len(self.nodes),
            "checked_edges": len(self.edges),
            "storage_backend": self.storage.backend(),
        }

    def export_filtered(
        self,
        *,
        relation_types: Optional[Set[RelationType]] = None,
        regulation_type: Optional[str] = None,
        domain: Optional[str] = None,
        include_inverse: bool = False,
    ) -> Dict[str, Any]:
        inverse = {
            RelationType.AMENDED_BY,
            RelationType.REPEALED_BY,
            RelationType.IMPLEMENTED_BY,
            RelationType.INTERPRETED_BY,
            RelationType.REFERENCED_BY,
        }
        nodes = self.search(
            "",
            relation_types=relation_types,
            regulation_type=regulation_type,
            domain=domain,
        )
        if not nodes and not (relation_types or regulation_type or domain):
            nodes = list(self.snapshot_nodes())
        node_ids = {n.id for n in nodes}
        edges = [
            e
            for e in self.edges
            if e.source_id in node_ids
            and e.target_id in node_ids
            and (include_inverse or e.relation not in inverse)
            and (relation_types is None or e.relation in relation_types)
        ]
        # Include neighbours of matched nodes so edges never point nowhere.
        for edge in edges:
            for nid in (edge.source_id, edge.target_id):
                if nid not in node_ids:
                    node_ids.add(nid)
                    nodes.append(self.nodes[nid])
        return {
            "nodes": [n.to_dict() for n in nodes if n.id in node_ids],
            "edges": [e.to_dict() for e in edges],
            "stats": self._stats(nodes, edges),
            "filters": {
                "relation_types": [r.value for r in relation_types or []],
                "regulation_type": regulation_type,
                "domain": domain,
            },
            "demonstration_data": any(
                n.properties.get("data_origin") == "demonstration" for n in nodes
            ),
        }

    def _stats(self, nodes: Iterable[LegalNode], edges: Iterable[LegalEdge]) -> Dict[str, Any]:
        node_list = list(nodes)
        edge_list = list(edges)
        return {
            "total_nodes": len(node_list),
            "total_edges": len(edge_list),
            "regulations": sum(1 for n in node_list if n.type == NodeType.REGULATION),
            "articles": sum(1 for n in node_list if n.type == NodeType.ARTICLE),
            "court_decisions": sum(1 for n in node_list if n.type == NodeType.COURT_DECISION),
            "concepts": sum(1 for n in node_list if n.type == NodeType.LEGAL_CONCEPT),
            "verified_nodes": sum(
                1 for n in node_list if n.properties.get("data_origin") == "verified"
            ),
            "demonstration_nodes": sum(
                1 for n in node_list if n.properties.get("data_origin") == "demonstration"
            ),
            "verified_edges": sum(
                1 for e in edge_list if e.verification_status == "verified"
            ),
        }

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

    def expand_evidence_graph(
        self, matched_terms: List[str], depth: int = 1
    ) -> Dict[str, Any]:
        """Expand search terms/citations into related graph entities."""
        visited_nodes: Dict[str, Dict[str, Any]] = {}
        relevant_edges: List[Dict[str, Any]] = []
        warnings: List[str] = []

        term_lower_list = [t.lower() for t in matched_terms if t]
        depth = max(1, min(int(depth), 3))

        seed_nodes = []
        for node_id, node in self.snapshot_items():
            haystack = f"{node.label} {node.title} {node_id}".lower()
            matched = False
            for term in term_lower_list:
                term = term.strip()
                if not term:
                    continue
                if " " in term:
                    # Multi-word issues match as phrases.
                    if term in haystack:
                        matched = True
                        break
                elif len(term) >= 3:
                    # Single tokens must match whole words; substring matching
                    # made "akhir" select "Pengakhiran".
                    if re.search(rf"\b{re.escape(term)}\b", haystack):
                        matched = True
                        break
            if matched:
                seed_nodes.append(node)

        frontier = list(seed_nodes)
        seen_edges: Set[Tuple[str, str, str]] = set()
        for _ in range(depth):
            next_frontier: List[LegalNode] = []
            for s_node in frontier:
                visited_nodes[s_node.id] = s_node.to_dict()
                validity = self.check_validity_and_amendments(s_node.id)
                warnings.extend(validity.get("warnings", []))
                for neighbor, edge in self.get_neighbors(s_node.id):
                    key = (edge.source_id, edge.target_id, edge.relation.value)
                    if key not in seen_edges:
                        relevant_edges.append(edge.to_dict())
                        seen_edges.add(key)
                    if neighbor.id not in visited_nodes:
                        visited_nodes[neighbor.id] = neighbor.to_dict()
                        next_frontier.append(neighbor)
            frontier = next_frontier
            if not frontier:
                break

        return {
            "nodes": list(visited_nodes.values()),
            "edges": relevant_edges,
            "warnings": list(set(warnings)),
        }

    def export_graph_for_ui(self) -> Dict[str, Any]:
        """Return nodes and edges ready for frontend graph visualization."""
        primary_edges = [
            e
            for e in self.edges
            if e.relation
            not in (
                RelationType.AMENDED_BY,
                RelationType.REPEALED_BY,
                RelationType.IMPLEMENTED_BY,
                RelationType.INTERPRETED_BY,
                RelationType.REFERENCED_BY,
            )
        ]
        return {
            "nodes": [n.to_dict() for n in self.snapshot_nodes()],
            "edges": [e.to_dict() for e in primary_edges],
            "stats": self._stats(self.snapshot_nodes(), primary_edges),
            "demonstration_data": any(
                n.properties.get("data_origin") == "demonstration"
                for n in self.snapshot_nodes()
            ),
            "relationship_types": [r.value for r in RelationType],
            "storage_backend": self.storage.backend(),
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
_global_graph_lock = threading.Lock()


def get_legal_graph() -> LegalKnowledgeGraph:
    global _global_graph
    if _global_graph is None:
        with _global_graph_lock:
            if _global_graph is None:
                _global_graph = LegalKnowledgeGraph()
    return _global_graph
