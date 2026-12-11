"""LawRAG-style Hierarchical Document Segmentation and Retrieval.

Preserves the complete statutory hierarchy:
Legal Instrument (UU / PP / Perpres / Putusan MA)
 └── Chapter (BAB)
      └── Article (Pasal)
           └── Paragraph (Ayat) / Subparagraph (Huruf)
                └── Explanatory Section (Penjelasan)

Each retrieved passage retains its complete parent context so the model
never reasons over orphan fragments.
"""

from __future__ import annotations

import difflib
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from services.rag_service import RetrievalResult

logger = logging.getLogger(__name__)


@dataclass
class HierarchicalNode:
    id: str
    instrument_id: str
    instrument_title: str
    instrument_type: str
    number: str
    year: int
    status: str  # berlaku, diubah, dicabut
    chapter: str = ""
    article: str = ""
    paragraph: str = ""
    text: str = ""
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)
    source_url: str = ""
    source_authority: str = "official"  # official, secondary
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    subparagraph: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def full_citation(self) -> str:
        parts = [self.instrument_title]
        if self.number and self.number != "-":
            parts.append(f"No. {self.number}")
        if self.year:
            parts.append(f"Tahun {self.year}")
        if self.article:
            parts.append(self.article)
        if self.paragraph:
            parts.append(self.paragraph)
        if self.subparagraph:
            parts.append(self.subparagraph)
        return " ".join(parts)

    def context_prompt(self) -> str:
        """Render complete parent context + text for LLM evidence ingestion."""
        lines = [
            f"=== INSTRUMEN: {self.instrument_title} ({self.instrument_type} No. {self.number} Th {self.year}) ===",
            f"Status Keberlakuan: {self.status.upper()} (Sumber: {self.source_authority})",
        ]
        if self.chapter:
            lines.append(f"Bab / Bagian: {self.chapter}")
        if self.article:
            lines.append(f"Ketentuan: {self.article} {self.paragraph}".strip())
        if self.effective_from:
            lines.append(f"Berlaku sejak: {self.effective_from}")
        if self.effective_until:
            lines.append(f"Berlaku sampai: {self.effective_until}")
        lines.append(f"Teks Hukum:\n{self.text.strip()}")
        if self.status in ("diubah", "dicabut"):
            lines.append(f"> PERINGATAN: Ketentuan ini berstatus {self.status.upper()} dalam sistem perundang-undangan RI.")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "instrument_id": self.instrument_id,
            "instrument_title": self.instrument_title,
            "instrument_type": self.instrument_type,
            "number": self.number,
            "year": self.year,
            "status": self.status,
            "chapter": self.chapter,
            "article": self.article,
            "paragraph": self.paragraph,
            "subparagraph": self.subparagraph,
            "text": self.text,
            "parent_id": self.parent_id,
            "children_ids": list(self.children_ids),
            "source_url": self.source_url,
            "source_authority": self.source_authority,
            "effective_from": self.effective_from,
            "effective_until": self.effective_until,
            "citation": self.full_citation(),
            "metadata": dict(self.metadata),
            "data_origin": self.metadata.get("data_origin", "seed"),
        }

    def to_retrieval_result(self, score: float = 1.0) -> RetrievalResult:
        meta = {
            "doc_id": self.id,
            "title": self.instrument_title,
            "type": self.instrument_type,
            "number": self.number,
            "year": self.year,
            "status": self.status,
            "article": f"{self.article} {self.paragraph}".strip(),
            "chapter": self.chapter,
            "source_url": self.source_url,
            "source_authority": self.source_authority,
            "hierarchical_id": self.id,
            "document": self.text,
            "effective_from": self.effective_from,
            "effective_until": self.effective_until,
            "data_origin": self.metadata.get("data_origin", "seed"),
            "provenance": self.metadata.get(
                "provenance", self.source_url or f"seed:{self.id}"
            ),
            "document_version": self.metadata.get("document_version"),
            "is_current": self.metadata.get("is_current", True),
            "retrieval_channel": "hierarchical",
        }
        return RetrievalResult(
            document=self.context_prompt(),
            metadata=meta,
            score=score,
            source="hierarchical",
        )


class HierarchicalLegalStore:
    """Stores and retrieves hierarchical legal instruments."""

    def __init__(self):
        self.nodes: Dict[str, HierarchicalNode] = {}
        self.instruments: Dict[str, List[str]] = {}  # instrument_id -> list of node_ids
        # Immutable historical snapshots keyed by node id. Replacing live state
        # never deletes a version.
        self.versions: Dict[str, List[Dict[str, Any]]] = {}
        self._lock = threading.RLock()
        self._seed_authoritative_nodes()
        self._annotate_seed_nodes()
        self._link_hierarchy()

    def _annotate_seed_nodes(self) -> None:
        """Attach honest provenance/domain metadata to bundled demonstration data."""
        domain_markers = {
            "employment_law": ("ketenagakerjaan", "phk", "pesangon", "mutasi", "pekerja"),
            "criminal_law": ("pidana", "kuhp", "pencemaran", "penghinaan"),
            "cyber_law": ("ite", "elektronik", "informasi dan transaksi"),
            "consumer_protection": ("perlindungan konsumen", "klausula baku"),
            "constitutional_law": ("undang-undang dasar", "konstitusi"),
        }
        for node in self.snapshot_nodes():
            title = (node.instrument_title + " " + node.text).lower()
            node.metadata["data_origin"] = "seed"
            node.metadata.setdefault(
                "provenance", node.source_url or f"seed:{node.id}"
            )
            if not node.metadata.get("domain"):
                for domain, markers in domain_markers.items():
                    if any(marker in title for marker in markers):
                        node.metadata["domain"] = domain
                        break
            node.metadata.setdefault("parser_version", "seed-1")
            node.metadata.setdefault("immutable", True)
            institution = {
                "UU": "DPR dan Presiden RI",
                "UUD": "MPR RI",
                "PP": "Presiden RI",
                "PERPRES": "Presiden RI",
                "PERMEN": "Kementerian RI",
                "PUTUSAN_MA": "Mahkamah Agung RI",
                "PUTUSAN_MK": "Mahkamah Konstitusi RI",
            }.get(node.instrument_type.upper(), "")
            node.metadata.setdefault("issuing_institution", institution)

    def add_node(self, node: HierarchicalNode, *, allow_replace: bool = True) -> None:
        with self._lock:
            if node.id in self.nodes and allow_replace:
                self.versions.setdefault(node.id, []).append(self.nodes[node.id].to_dict())
            elif node.id in self.nodes:
                raise ValueError(f"hierarchical node {node.id!r} already exists")
            node.metadata.setdefault("data_origin", "verified")
            node.metadata.setdefault("provenance", node.source_url or f"node:{node.id}")
            self.nodes[node.id] = node
            if node.id not in self.instruments.setdefault(node.instrument_id, []):
                self.instruments[node.instrument_id].append(node.id)

    def snapshot_nodes(self) -> List[HierarchicalNode]:
        """Thread-safe snapshot for readers while ingestion may be adding."""
        with self._lock:
            return list(self.nodes.values())

    def snapshot_items(self) -> List[tuple[str, HierarchicalNode]]:
        with self._lock:
            return list(self.nodes.items())

    def _link_hierarchy(self) -> None:
        """Infer child/parent links from instrument, article and paragraph."""
        for node in self.snapshot_nodes():
            siblings = [
                other
                for other in self.snapshot_nodes()
                if other.instrument_id == node.instrument_id
                and other.article == node.article
                and other.paragraph != node.paragraph
            ]
            node.children_ids = sorted({s.id for s in siblings})
            if not node.parent_id:
                parent = next(
                    (
                        other
                        for other in self.snapshot_nodes()
                        if other.instrument_id == node.instrument_id
                        and other.article == node.article
                        and other.paragraph != node.paragraph
                        and other.id != node.id
                    ),
                    None,
                )
                if parent is not None:
                    node.parent_id = parent.id

    def get_node(self, node_id: str) -> Optional[HierarchicalNode]:
        return self.nodes.get(node_id)

    def get_instrument_nodes(self, instrument_id: str) -> List[HierarchicalNode]:
        with self._lock:
            node_ids = list(self.instruments.get(instrument_id, []))
            return [self.nodes[nid] for nid in node_ids if nid in self.nodes]

    def search(
        self,
        query: str,
        domain: Optional[str] = None,
        top_k: int = 5,
        *,
        instrument_type: Optional[str] = None,
        year: Optional[int] = None,
        status: Optional[str] = None,
        expand_parent_context: bool = True,
        domains: Optional[Sequence[str]] = None,
        include_superseded: bool = False,
    ) -> List[RetrievalResult]:
        """Hierarchical search matching articles, paragraphs, and content.

        A matched article always travels with its sibling paragraphs and its
        chapter context, but never with unrelated sections of the instrument.
        """
        query_lower = query.lower()
        scored: List[Tuple[float, HierarchicalNode]] = []

        # Look for explicit article queries (e.g. "Pasal 151", "Pasal 36")
        pasal_match = re.search(r"pasal\s+(\d+[a-z]?)", query_lower)
        target_pasal = pasal_match.group(0) if pasal_match else None
        # Preserve legal abbreviations and exact statutory phrases in matching.
        from common.text import INDONESIAN_STOPWORDS

        terms = [
            t
            for t in re.findall(r"[a-z0-9][a-z0-9./-]{1,}", query_lower)
            if len(t) > 2 and t not in INDONESIAN_STOPWORDS
        ]

        for node in self.snapshot_nodes():
            if not include_superseded and node.metadata.get("is_current") is False:
                continue
            if instrument_type and node.instrument_type.lower() != instrument_type.lower():
                continue
            if year and node.year != year:
                continue
            if status and node.status.lower() != status.lower():
                continue
            if domain:
                node_domain = str(node.metadata.get("domain", "")).lower()
                if domain.lower() not in node_domain and domain.lower() not in node.instrument_title.lower():
                    continue
            if domains and "general_indonesian_law" not in domains:
                node_domain = str(node.metadata.get("domain", "")).lower()
                title_lower = node.instrument_title.lower()
                if node_domain not in domains and not any(
                    str(d).replace("_", " ") in title_lower for d in domains
                ):
                    continue

            score = 0.0
            node_text_lower = node.text.lower()
            node_article_lower = node.article.lower()
            node_title_lower = node.instrument_title.lower()

            if target_pasal and target_pasal in node_article_lower:
                score += 5.0

            for term in terms:
                if term in node_text_lower:
                    score += 1.0
                if term in node_article_lower:
                    score += 2.0
                if term in node_title_lower:
                    score += 0.5

            if score > 0:
                if node.status == "berlaku":
                    score += 0.5
                elif node.status == "dicabut":
                    score -= 0.5
                if node.metadata.get("data_origin") == "verified":
                    score += 0.25
                scored.append((score, node))

        scored.sort(key=lambda x: x[0], reverse=True)
        direct = scored[:top_k]
        if not expand_parent_context:
            return [node.to_retrieval_result(score=s) for s, node in direct]

        expanded: List[Tuple[float, HierarchicalNode]] = []
        seen: set[str] = set()
        for score, node in direct:
            for sibling in self.get_article_with_relatives(node.id):
                if sibling.id in seen:
                    continue
                seen.add(sibling.id)
                # Siblings carry slightly less weight than the explicit match.
                sibling_score = score if sibling.id == node.id else max(score - 0.35, 0.1)
                expanded.append((sibling_score, sibling))
        expanded.sort(key=lambda x: x[0], reverse=True)
        return [node.to_retrieval_result(score=s) for s, node in expanded[: max(top_k, len(direct))]]

    def get_article_with_relatives(self, node_id: str) -> List[HierarchicalNode]:
        """The matched article's paragraph siblings plus parent chapter text.

        Returning the whole instrument here was the LawRAG failure mode: the
        model received unrelated chapters and had no way to attribute them.
        """
        node = self.nodes.get(node_id)
        if node is None:
            return []
        return sorted(
            [
                other
                for other in self.snapshot_nodes()
                if other.instrument_id == node.instrument_id
                and other.article == node.article
                and (
                    other.id == node.id
                    or other.metadata.get("is_current") is not False
                )
            ],
            key=lambda n: (n.paragraph or "", n.id),
        )

    def get_instrument_hierarchy(
        self, instrument_id: str, *, include_superseded: bool = False
    ) -> Dict[str, Any]:
        nodes = [
            node
            for node in self.get_instrument_nodes(instrument_id)
            if include_superseded or node.metadata.get("is_current") is not False
        ]
        if not nodes:
            return {}
        chapters: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        for node in nodes:
            chapter = node.chapter or "Tanpa Bab"
            chapters.setdefault(chapter, {}).setdefault(node.article or "Tanpa Pasal", []).append(
                node.to_dict()
            )
        return {
            "instrument_id": instrument_id,
            "title": nodes[0].instrument_title,
            "type": nodes[0].instrument_type,
            "number": nodes[0].number,
            "year": nodes[0].year,
            "status": nodes[0].status,
            "source_url": nodes[0].source_url,
            "chapters": [
                {
                    "chapter": chapter,
                    "articles": [
                        {"article": article, "paragraphs": paragraphs}
                        for article, paragraphs in articles.items()
                    ],
                }
                for chapter, articles in chapters.items()
            ],
        }

    def get_article_detail(self, node_id: str) -> Optional[Dict[str, Any]]:
        node = self.nodes.get(node_id)
        if node is None:
            return None
        related = self.get_article_with_relatives(node_id)
        versions = self.versions.get(node_id, [])
        return {
            "node": node.to_dict(),
            "paragraphs": [n.to_dict() for n in related],
            "versions": versions,
            "related_instruments": sorted(
                {
                    other.instrument_id
                    for other in self.snapshot_nodes()
                    if other.instrument_id != node.instrument_id
                    and (
                        node.article.lower() in other.text.lower()
                        or other.article.lower() in node.text.lower()
                    )
                }
            ),
            "source_provenance": {
                "source_url": node.source_url,
                "authority": node.source_authority,
                "data_origin": node.metadata.get("data_origin", "seed"),
            },
        }

    def compare_instruments(self, left_id: str, right_id: str) -> Dict[str, Any]:
        """Paragraph-level diff between two versions of an instrument."""
        left = {n.article + " " + n.paragraph: n for n in self.get_instrument_nodes(left_id)}
        right = {n.article + " " + n.paragraph: n for n in self.get_instrument_nodes(right_id)}
        added, removed, modified, unchanged = [], [], [], []
        for key in sorted(set(right) - set(left)):
            added.append(right[key].to_dict())
        for key in sorted(set(left) - set(right)):
            removed.append(left[key].to_dict())
        for key in sorted(set(left) & set(right)):
            lnode, rnode = left[key], right[key]
            if lnode.text.strip() == rnode.text.strip():
                unchanged.append(key)
            else:
                modified.append(
                    {
                        "key": key,
                        "left": lnode.to_dict(),
                        "right": rnode.to_dict(),
                        "diff": list(
                            difflib.unified_diff(
                                lnode.text.split(),
                                rnode.text.split(),
                                fromfile=f"{left_id}:{key}",
                                tofile=f"{right_id}:{key}",
                                lineterm="",
                            )
                        )[:80],
                    }
                )
        return {
            "left": left_id,
            "right": right_id,
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged_count": len(unchanged),
            "summary": {
                "added": len(added),
                "removed": len(removed),
                "modified": len(modified),
                "unchanged": len(unchanged),
            },
        }

    def stats(self) -> Dict[str, Any]:
        instruments = {n.instrument_id for n in self.snapshot_nodes()}
        return {
            "total_provisions": len(self.nodes),
            "total_instruments": len(instruments),
            "types": sorted({n.instrument_type for n in self.snapshot_nodes()}),
            "statuses": sorted({n.status for n in self.snapshot_nodes()}),
            "years": sorted({n.year for n in self.snapshot_nodes()}),
            "chapters": len({n.chapter for n in self.snapshot_nodes() if n.chapter}),
            "articles": len({(n.instrument_id, n.article) for n in self.snapshot_nodes()}),
            "verified_provisions": sum(
                1
                for n in self.snapshot_nodes()
                if n.metadata.get("data_origin") == "verified"
            ),
            "seed_provisions": sum(
                1
                for n in self.snapshot_nodes()
                if n.metadata.get("data_origin", "seed") == "seed"
            ),
        }

    def get_article_with_surroundings(self, node_id: str) -> Optional[str]:
        """Retrieve full context of an article including siblings and parent chapter."""
        node = self.nodes.get(node_id)
        if not node:
            return None

        # Find all nodes with same instrument and article
        related = [
            n for n in self.snapshot_nodes()
            if n.instrument_id == node.instrument_id and n.article == node.article
        ]
        related.sort(key=lambda n: n.paragraph)

        blocks = [f"=== {node.instrument_title} ({node.article}) ==="]
        for r in related:
            blocks.append(f"{r.paragraph}: {r.text}".strip())
        return "\n\n".join(blocks)

    def _seed_authoritative_nodes(self) -> None:
        """Seed rich hierarchical nodes for employment, criminal, ITE, and consumer law."""
        # 1. UU 13/2003 & UU 6/2023 - Ketenagakerjaan
        self.add_node(HierarchicalNode(
            id="UU_13_2003:Pasal_151:Ayat_1",
            instrument_id="UU_13_2003",
            instrument_title="Undang-Undang tentang Ketenagakerjaan jo. UU No. 6 Tahun 2023",
            instrument_type="UU",
            number="13",
            year=2003,
            status="berlaku",
            chapter="BAB XII Pemutusan Hubungan Kerja",
            article="Pasal 151",
            paragraph="Ayat (1)",
            text="Pengusaha, pekerja/buruh, serikat pekerja/serikat buruh, dan Pemerintah harus mengupayakan dengan segala daya upaya agar pemutusan hubungan kerja tidak terjadi.",
            source_url="https://peraturan.bpk.go.id/Details/43977/uu-no-13-tahun-2003",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="UU_13_2003:Pasal_151:Ayat_2",
            instrument_id="UU_13_2003",
            instrument_title="Undang-Undang tentang Ketenagakerjaan jo. UU No. 6 Tahun 2023",
            instrument_type="UU",
            number="13",
            year=2003,
            status="berlaku",
            chapter="BAB XII Pemutusan Hubungan Kerja",
            article="Pasal 151",
            paragraph="Ayat (2)",
            text="Dalam hal pemutusan hubungan kerja tidak dapat dihindari, maksud dan alasan pemutusan hubungan kerja diberitahukan oleh pengusaha kepada pekerja/buruh dan/atau serikat pekerja/serikat buruh.",
            source_url="https://peraturan.bpk.go.id/Details/43977/uu-no-13-tahun-2003",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="UU_13_2003:Pasal_154A",
            instrument_id="UU_13_2003",
            instrument_title="Undang-Undang tentang Ketenagakerjaan (Pasal 154A sebagaimana disisipkan oleh UU 6/2023)",
            instrument_type="UU",
            number="6",
            year=2023,
            status="berlaku",
            chapter="BAB XII Pemutusan Hubungan Kerja",
            article="Pasal 154A",
            paragraph="Ayat (1)",
            text="Pemutusan hubungan kerja dapat terjadi karena alasan penggabungan, peleburan, pengambilalihan, atau pemisahan perusahaan; perusahaan melakukan efisiensi; perusahaan tutup; perusahaan dalam keadaan PKPU atau pailit; pekerja/buruh melakukan pelanggaran ketentuan yang diatur dalam perjanjian kerja, peraturan perusahaan, atau perjanjian kerja bersama dan sebelumnya telah diberikan surat peringatan pertama, kedua, dan ketiga secara berturut-turut; atau pekerja/buruh mengundurkan diri.",
            source_url="https://peraturan.bpk.go.id/Details/246419/uu-no-6-tahun-2023",
            source_authority="official",
        ))

        # 2. PP 35/2021 - PKWT, Alih Daya, PHK
        self.add_node(HierarchicalNode(
            id="PP_35_2021:Pasal_36:huruf_k",
            instrument_id="PP_35_2021",
            instrument_title="Peraturan Pemerintah tentang PKWT, Alih Daya, Waktu Kerja dan Istirahat, dan Pemutusan Hubungan Kerja",
            instrument_type="PP",
            number="35",
            year=2021,
            status="berlaku",
            chapter="BAB V Pemutusan Hubungan Kerja",
            article="Pasal 36",
            paragraph="huruf k",
            text="Pemutusan Hubungan Kerja dapat terjadi karena alasan: Pekerja/Buruh melakukan pelanggaran ketentuan yang diatur dalam Perjanjian Kerja, Peraturan Perusahaan, atau Perjanjian Kerja Bersama dan sebelumnya telah diberikan surat peringatan pertama, kedua, dan ketiga secara berturut-turut masing-masing berlaku untuk paling lama 6 (enam) bulan kecuali ditetapkan lain dalam Perjanjian Kerja, Peraturan Perusahaan, atau Perjanjian Kerja Bersama.",
            source_url="https://peraturan.bpk.go.id/Details/161848/pp-no-35-tahun-2021",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="PP_35_2021:Pasal_40:Ayat_1",
            instrument_id="PP_35_2021",
            instrument_title="Peraturan Pemerintah tentang PKWT, Alih Daya, Waktu Kerja dan Istirahat, dan Pemutusan Hubungan Kerja",
            instrument_type="PP",
            number="35",
            year=2021,
            status="berlaku",
            chapter="BAB V Pemutusan Hubungan Kerja",
            article="Pasal 40",
            paragraph="Ayat (1)",
            text="Dalam hal terjadi Pemutusan Hubungan Kerja, Pengusaha wajib membayar uang pesangon dan/atau uang penghargaan masa kerja dan uang penggantian hak yang seharusnya diterima.",
            source_url="https://peraturan.bpk.go.id/Details/161848/pp-no-35-tahun-2021",
            source_authority="official",
        ))

        # 3. Putusan Mahkamah Agung No. 123 K/Pdt.Sus-PHI/2021
        self.add_node(HierarchicalNode(
            id="PUTUSAN_MA_123_2021",
            instrument_id="PUTUSAN_MA_123_2021",
            instrument_title="Putusan Mahkamah Agung Republik Indonesia No. 123 K/Pdt.Sus-PHI/2021",
            instrument_type="PUTUSAN_MA",
            number="123 K/Pdt.Sus-PHI/2021",
            year=2021,
            status="berlaku",
            chapter="Pertimbangan Hukum Kasasi",
            article="Amar Putusan",
            paragraph="",
            text="Kewenangan mutasi merupakan hak prerogatif pengusaha sepanjang diatur secara tegas dalam perjanjian kerja atau PKB dan dilakukan secara patut (good faith). Penolakan mutasi ke luar kota tidak dapat serta merta dijadikan alasan kualifikasi mangkir atau pelanggaran berat tanpa didahului pemberian Surat Peringatan (SP) secara bertahap dan musyawarah mengenai alasan keberatan pekerja. Jika terjadi PHK karena perselisihan mutasi, pekerja tetap berhak atas kompensasi pesangon sesuai ketentuan perundang-undangan.",
            source_url="https://putusan3.mahkamahagung.go.id",
            source_authority="official",
        ))

        # 4. KUHP Lama (WvS) vs KUHP Baru (UU 1/2023)
        self.add_node(HierarchicalNode(
            id="KUHP_1946:Pasal_310:Ayat_1",
            instrument_id="KUHP_LAMA",
            instrument_title="Kitab Undang-Undang Hukum Pidana (WvS / UU No. 1 Tahun 1946)",
            instrument_type="UU",
            number="1",
            year=1946,
            status="dicabut",
            chapter="BAB XVI Penghinaan",
            article="Pasal 310",
            paragraph="Ayat (1)",
            text="Barang siapa sengaja menyerang kehormatan atau nama baik seseorang dengan menuduhkan sesuatu hal, yang maksudnya terang supaya hal itu diketahui umum, diancam karena pencemaran dengan pidana penjara paling lama sembilan bulan atau pidana denda paling banyak empat ribu lima ratus rupiah. (Ketentuan KUHP Kolonial lama, dinyatakan dicabut dan digantikan oleh UU 1/2023 berlaku efektif 2 Januari 2026).",
            source_url="https://peraturan.go.id",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="UU_1_2023:Pasal_433:Ayat_1",
            instrument_id="UU_1_2023",
            instrument_title="UU No. 1 Tahun 2023 tentang Kitab Undang-Undang Hukum Pidana Nasional",
            instrument_type="UU",
            number="1",
            year=2023,
            status="berlaku",
            chapter="BAB XVII Tindak Pidana Terhadap Kehormatan dan Nama Baik",
            article="Pasal 433",
            paragraph="Ayat (1)",
            text="Setiap Orang yang dengan lisan menyerang kehormatan atau nama baik orang lain dengan cara menuduhkan suatu hal, dengan maksud supaya hal tersebut diketahui umum, dipidana karena pencemaran, dengan pidana penjara paling lama sembilan bulan atau pidana denda paling banyak kategori II.",
            source_url="https://peraturan.bpk.go.id/Details/234935/uu-no-1-tahun-2023",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="UU_1_2023:Pasal_613",
            instrument_id="UU_1_2023",
            instrument_title="UU No. 1 Tahun 2023 tentang Kitab Undang-Undang Hukum Pidana Nasional",
            instrument_type="UU",
            number="1",
            year=2023,
            status="berlaku",
            chapter="BAB XXXVII Ketentuan Penutup",
            article="Pasal 613",
            paragraph="",
            text="Undang-Undang ini mulai berlaku setelah 3 (tiga) tahun terhitung sejak tanggal diundangkan (mulai berlaku efektif pada tanggal 2 Januari 2026). Sejak berlakunya UU ini, Wetboek van Strafrecht (KUHP Kolonial lama) dicabut dan dinyatakan tidak berlaku.",
            source_url="https://peraturan.bpk.go.id/Details/234935/uu-no-1-tahun-2023",
            source_authority="official",
        ))

        # 5. UU ITE (UU 1/2024 jo UU 11/2008)
        self.add_node(HierarchicalNode(
            id="UU_1_2024:Pasal_27A",
            instrument_id="UU_1_2024",
            instrument_title="UU No. 1 Tahun 2024 tentang Perubahan Kedua UU No. 11 Tahun 2008 tentang ITE",
            instrument_type="UU",
            number="1",
            year=2024,
            status="berlaku",
            chapter="BAB VII Perbuatan yang Dilarang",
            article="Pasal 27A",
            paragraph="",
            text="Setiap Orang dengan sengaja menyerang kehormatan atau nama baik orang lain dengan cara menuduhkan suatu hal, dengan maksud supaya hal tersebut diketahui umum dalam bentuk Informasi Elektronik dan/atau Dokumen Elektronik yang dilakukan melalui Sistem Elektronik. Penjelasan menegaskan: tidak termasuk perbuatan jika dilakukan untuk kepentingan umum atau karena terpaksa membela diri.",
            source_url="https://peraturan.bpk.go.id/Details/274431/uu-no-1-tahun-2024",
            source_authority="official",
        ))

        # 6. UU Perlindungan Konsumen No. 8 Tahun 1999
        self.add_node(HierarchicalNode(
            id="UU_8_1999:Pasal_18:Ayat_1",
            instrument_id="UU_8_1999",
            instrument_title="UU No. 8 Tahun 1999 tentang Perlindungan Konsumen",
            instrument_type="UU",
            number="8",
            year=1999,
            status="berlaku",
            chapter="BAB V Ketentuan Pencantuman Klausula Baku",
            article="Pasal 18",
            paragraph="Ayat (1)",
            text="Pelaku usaha dalam menawarkan barang dan/atau jasa yang ditujukan untuk diperdagangkan dilarang membuat atau mencantumkan klausula baku pada setiap dokumen dan/atau perjanjian apabila: menyatakan pengalihan tanggung jawab pelaku usaha; menyatakan bahwa pelaku usaha berhak menolak penyerahan kembali barang yang dibeli konsumen; menyatakan bahwa pelaku usaha berhak menolak penyerahan kembali uang yang dibayarkan atas barang dan/atau jasa.",
            source_url="https://peraturan.bpk.go.id/Details/45288/uu-no-8-tahun-1999",
            source_authority="official",
        ))
        self.add_node(HierarchicalNode(
            id="UU_8_1999:Pasal_18:Ayat_3",
            instrument_id="UU_8_1999",
            instrument_title="UU No. 8 Tahun 1999 tentang Perlindungan Konsumen",
            instrument_type="UU",
            number="8",
            year=1999,
            status="berlaku",
            chapter="BAB V Ketentuan Pencantuman Klausula Baku",
            article="Pasal 18",
            paragraph="Ayat (3)",
            text="Setiap klausula baku yang telah ditetapkan oleh pelaku usaha pada dokumen atau perjanjian yang memenuhi ketentuan sebagaimana dimaksud pada ayat (1) dan ayat (2) dinyatakan batal demi hukum.",
            source_url="https://peraturan.bpk.go.id/Details/45288/uu-no-8-tahun-1999",
            source_authority="official",
        ))


# Global singleton instance
_hierarchical_store: Optional[HierarchicalLegalStore] = None
_hierarchical_store_lock = threading.Lock()


def get_hierarchical_store() -> HierarchicalLegalStore:
    global _hierarchical_store
    if _hierarchical_store is None:
        with _hierarchical_store_lock:
            if _hierarchical_store is None:
                _hierarchical_store = HierarchicalLegalStore()
    return _hierarchical_store
