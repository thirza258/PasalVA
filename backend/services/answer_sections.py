"""Canonical ten-section legal answer structure.

Generation models drift: one answer uses "Kesimpulan Singkat", another
"Ringkasan", another an unnumbered heading. Downstream exporters and the UI
need one stable shape, so sections are parsed once here with alias handling.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

ANSWER_SECTION_KEYS: List[str] = [
    "executive_summary",
    "legal_issues",
    "applicable_regulations",
    "relevant_articles",
    "legal_interpretation",
    "regulatory_relationships",
    "potential_conflicts",
    "legal_risks",
    "conclusion",
    "sources_and_references",
]

ANSWER_SECTION_LABELS: Dict[str, str] = {
    "executive_summary": "Ringkasan Eksekutif",
    "legal_issues": "Isu Hukum",
    "applicable_regulations": "Peraturan yang Berlaku",
    "relevant_articles": "Pasal yang Relevan",
    "legal_interpretation": "Interpretasi Hukum",
    "regulatory_relationships": "Hubungan Antarperaturan",
    "potential_conflicts": "Potensi Konflik",
    "legal_risks": "Risiko Hukum",
    "conclusion": "Kesimpulan",
    "sources_and_references": "Sumber dan Rujukan",
}

# Ordered aliases; first match wins. Matching is normalised lowercase.
_ALIASES: Dict[str, Iterable[str]] = {
    "executive_summary": (
        "ringkasan eksekutif",
        "kesimpulan singkat",
        "ringkasan",
        "executive summary",
        "jawaban singkat",
    ),
    "legal_issues": (
        "isu hukum",
        "masalah hukum",
        "legal issue",
        "isu yang dianalisis",
    ),
    "applicable_regulations": (
        "peraturan yang berlaku",
        "dasar hukum",
        "peraturan perundang-undangan",
        "regulasi yang berlaku",
        "landasan hukum",
    ),
    "relevant_articles": (
        "pasal yang relevan",
        "ketentuan yang relevan",
        "pasal terkait",
        "relevant articles",
    ),
    "legal_interpretation": (
        "interpretasi hukum",
        "analisis hukum",
        "pembahasan hukum",
        "penerapan terhadap fakta",
        "penerapan hukum",
        "analisis",
        "penafsiran",
    ),
    "regulatory_relationships": (
        "hubungan antarperaturan",
        "hubungan peraturan",
        "peraturan terkait",
        "peraturan terkait dan putusan pengadilan",
        "hubungan regulasi",
        "regulatory relationships",
    ),
    "potential_conflicts": (
        "potensi konflik",
        "konflik peraturan",
        "konflik hukum",
        "potential conflicts",
    ),
    "legal_risks": (
        "risiko hukum",
        "pengecualian dan risiko",
        "risiko",
        "legal risks",
    ),
    "conclusion": (
        "kesimpulan",
        "konklusi",
        "conclusion",
    ),
    "sources_and_references": (
        "sumber dan rujukan",
        "sumber dan kutipan",
        "sumber",
        "rujukan",
        "referensi",
        "sources and references",
        "sources",
    ),
}

_HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\d{1,2}[.)]\s*)?(?P<title>[A-Za-zÀ-ÿ0-9][^\n:]{2,80})\s*$",
    re.MULTILINE,
)


def _normalise_heading(text: str) -> str:
    cleaned = re.sub(r"^[#\s\d.)\-–—]+", "", text).strip(" :#*")
    cleaned = re.sub(r"\s+", " ", cleaned).lower()
    return cleaned


def _classify(heading: str) -> str | None:
    normalised = _normalise_heading(heading)
    for key, aliases in _ALIASES.items():
        if any(normalised == alias or normalised.startswith(alias + " ") for alias in aliases):
            return key
    # Last-resort substring matching only for reasonably specific aliases.
    for key, aliases in _ALIASES.items():
        if any(alias in normalised for alias in aliases if len(alias) > 6):
            return key
    return None


def extract_sections(markdown: str) -> Dict[str, List[str]]:
    """Split markdown into the canonical sections.

    Content before the first recognised heading is treated as an executive
    summary. Only lines under a recognised heading are assigned; unknown
    headings are appended to the previous section because a legal opinion
    often uses subheadings (for example "a. Pertimbangan Mahkamah Agung").
    """
    sections: Dict[str, List[str]] = {key: [] for key in ANSWER_SECTION_KEYS}
    current: str = "executive_summary"
    buffer: List[str] = []

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if not text:
            return
        # Preserve paragraphs as list entries; renderers can still handle
        # multi-line bullets.
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        sections[current].extend(paragraphs or [text])

    for line in (markdown or "").splitlines():
        heading_match = _HEADING_RE.match(line)
        is_heading = bool(
            line.strip().startswith("#")
            or re.match(r"^\s*\d{1,2}[.)]\s+[A-ZÀ-Ý]", line)
        )
        if is_heading and heading_match:
            key = _classify(heading_match.group("title"))
            if key:
                flush()
                buffer = []
                current = key
                continue
        buffer.append(line)
    flush()

    if not any(sections.values()):
        sections["executive_summary"] = [markdown.strip()] if markdown.strip() else []
    return sections


def sections_to_dict(sections: Dict[str, List[str]]) -> Dict[str, Any]:
    return {
        "order": list(ANSWER_SECTION_KEYS),
        "labels": dict(ANSWER_SECTION_LABELS),
        "sections": {key: sections.get(key, []) for key in ANSWER_SECTION_KEYS},
    }