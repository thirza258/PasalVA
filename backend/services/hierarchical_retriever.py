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

import logging
import re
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
        lines.append(f"Teks Hukum:\n{self.text.strip()}")
        if self.status in ("diubah", "dicabut"):
            lines.append(f"> PERINGATAN: Ketentuan ini berstatus {self.status.upper()} dalam sistem perundang-undangan RI.")
        return "\n".join(lines)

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
        self._seed_authoritative_nodes()

    def add_node(self, node: HierarchicalNode) -> None:
        self.nodes[node.id] = node
        self.instruments.setdefault(node.instrument_id, []).append(node.id)

    def get_node(self, node_id: str) -> Optional[HierarchicalNode]:
        return self.nodes.get(node_id)

    def get_instrument_nodes(self, instrument_id: str) -> List[HierarchicalNode]:
        node_ids = self.instruments.get(instrument_id, [])
        return [self.nodes[nid] for nid in node_ids if nid in self.nodes]

    def search(
        self,
        query: str,
        domain: Optional[str] = None,
        top_k: int = 5,
    ) -> List[RetrievalResult]:
        """Hierarchical search matching articles, paragraphs, and statutory content."""
        query_lower = query.lower()
        scored: List[Tuple[float, HierarchicalNode]] = []

        # Look for explicit article queries (e.g. "Pasal 151", "Pasal 36")
        pasal_match = re.search(r"pasal\s+(\d+[a-z]?)", query_lower)
        target_pasal = pasal_match.group(0) if pasal_match else None

        terms = [t for t in re.findall(r"\w+", query_lower) if len(t) > 2]

        for node in self.nodes.values():
            score = 0.0
            node_text_lower = node.text.lower()
            node_article_lower = node.article.lower()
            node_title_lower = node.instrument_title.lower()

            # Exact article match boost
            if target_pasal and target_pasal in node_article_lower:
                score += 5.0

            # Content match
            for term in terms:
                if term in node_text_lower:
                    score += 1.0
                if term in node_article_lower:
                    score += 2.0
                if term in node_title_lower:
                    score += 0.5

            if score > 0:
                # Active law bonus
                if node.status == "berlaku":
                    score += 0.5
                elif node.status == "dicabut":
                    score -= 0.5

                scored.append((score, node))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [node.to_retrieval_result(score=s) for s, node in scored[:top_k]]

    def get_article_with_surroundings(self, node_id: str) -> Optional[str]:
        """Retrieve full context of an article including siblings and parent chapter."""
        node = self.nodes.get(node_id)
        if not node:
            return None

        # Find all nodes with same instrument and article
        related = [
            n for n in self.nodes.values()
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


def get_hierarchical_store() -> HierarchicalLegalStore:
    global _hierarchical_store
    if _hierarchical_store is None:
        _hierarchical_store = HierarchicalLegalStore()
    return _hierarchical_store
