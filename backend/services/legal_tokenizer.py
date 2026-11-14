"""Indonesian Legal Tokenizer for Sparse (BM25) Retrieval.

Preserves exact Indonesian statutory citations, numbering, and legal terms:
- 'Undang-Undang', 'Peraturan Pemerintah', 'Peraturan Presiden'
- 'Pasal 28', 'Ayat (2)', 'huruf a'
- 'jo.', 'KUHP', 'KUHPerdata', 'UU ITE', 'Cipta Kerja'
- 'sebagaimana dimaksud', 'tidak berlaku', 'dicabut', 'diubah'
"""

from __future__ import annotations

import re
from typing import List, Sequence

# Canonical stopwords that should NOT strip legal qualifiers
LEGAL_PRESERVED_TERMS = {
    "undang-undang", "uu", "peraturan", "pemerintah", "pp", "perpres", "permen",
    "pasal", "ayat", "huruf", "angka", "bab", "bagian", "paragraf", "jo", "juncto",
    "kuhp", "kuhperdata", "kuhap", "uud", "ite", "cipta", "kerja",
    "berlaku", "dicabut", "diubah", "sebagaimana", "dimaksud", "tidak", "batal",
    "phk", "pkwt", "pkwtt", "pesangon", "mutasi", "ganti", "rugi"
}

# Regex to capture statutory expressions before standard word splitting
LEGAL_EXPR_PATTERN = re.compile(
    r"\b(?:undang-undang|uu|peraturan\s+pemerintah|pp|perpres)\s+(?:nomor|no\.?)?\s*\d+(?:\s+tahun\s+\d{4})?"
    r"|\bpasal\s+\d+[a-z]?(?:\s+ayat\s*\(\d+\))?(?:\s+huruf\s+[a-z])?"
    r"|\bayat\s*\(\d+\)"
    r"|\bhuruf\s+[a-z]\b"
    r"|\bjo\.|\bjuncto\b"
    r"|\bsebagaimana\s+dimaksud\b"
    r"|\btidak\s+berlaku\b",
    re.IGNORECASE,
)


def legal_tokenize(text: str, stopwords: Sequence[str] = ()) -> List[str]:
    """Tokenize Indonesian legal text while preserving statutory citations and composite terms."""
    if not text or not text.strip():
        return []

    tokens: List[str] = []
    text_lower = text.lower()

    # 1. Extract protected statutory phrases
    found_spans = []
    for match in LEGAL_EXPR_PATTERN.finditer(text_lower):
        token = re.sub(r"\s+", " ", match.group(0).strip())
        tokens.append(token)
        found_spans.append((match.start(), match.end()))

    # 2. Extract standard alphanumeric words outside the protected spans
    # Replace matched spans with whitespace
    modified_text = list(text_lower)
    for start, end in found_spans:
        for i in range(start, end):
            modified_text[i] = " "
    remaining_text = "".join(modified_text)

    # Standard word tokenization
    raw_words = re.findall(r"[a-z0-9\-_]{2,}", remaining_text)
    sw_set = set(stopwords) - LEGAL_PRESERVED_TERMS

    for word in raw_words:
        cleaned = word.strip("-_")
        if len(cleaned) < 2:
            continue
        if cleaned in sw_set and cleaned not in LEGAL_PRESERVED_TERMS:
            continue
        tokens.append(cleaned)

    return tokens
