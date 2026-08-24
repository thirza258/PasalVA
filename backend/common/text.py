"""Indonesian-aware text helpers with no heavyweight dependencies.

Two problems this replaces:

1. The BM25 tokenizer ran ``re.sub(r'[^a-zA-Z0-9\\s]', '', text)``, which
   destroys the hyphen. Indonesian marks plurals and many fixed terms by
   reduplication — "undang-undang" (statute), "hak-hak" (rights),
   "perundang-undangan" — so that regex turned the single most important token
   in a legal corpus into the meaningless "undangundang". It also stripped every
   accented character.

2. ``nltk.word_tokenize`` / ``sent_tokenize`` raise ``LookupError`` unless the
   punkt data has been downloaded out of band. Library code should not depend on
   an implicit, network-fetched side artifact for something this simple.
"""

from __future__ import annotations

import re
from typing import List, Set

# Words carrying no discriminative power in Indonesian legal queries.
INDONESIAN_STOPWORDS: Set[str] = {
    "ada", "adalah", "adanya", "agar", "akan", "aku", "antara", "apa",
    "apabila", "atas", "atau", "bagaimana", "bagi", "bahwa", "banyak", "bila",
    "bisa", "boleh", "buat", "dalam", "dan", "dapat", "dari", "daripada",
    "dengan", "di", "dia", "hal", "harus", "ia", "ini", "itu", "jadi", "jika",
    "juga", "kalau", "kami", "kamu", "karena", "ke", "kepada", "ketika",
    "lain", "lagi", "maka", "mana", "masih", "mereka", "mungkin", "namun",
    "oleh", "pada", "paling", "para", "pun", "saat", "saja", "sampai", "sangat",
    "saya", "se", "sebagai", "sebuah", "secara", "sedang", "segala", "sehingga",
    "sejak", "selain", "selama", "seluruh", "sementara", "serta", "sesuai",
    "setelah", "siapa", "suatu", "sudah", "supaya", "tanpa", "tapi", "telah",
    "tentang", "terhadap", "termasuk", "tersebut", "tetapi", "tidak", "untuk",
    "yaitu", "yakni", "yang",
}

# Word characters plus the internal hyphen and apostrophe. \w is unicode-aware
# under Python 3, so accented and non-ASCII letters survive.
_TOKEN_RE = re.compile(r"\w+(?:[-'’]\w+)*", re.UNICODE)

# Abbreviations that must not be treated as a sentence boundary. Indonesian
# legal text is dense with these.
_ABBREVIATIONS = {
    "no", "nomor", "hlm", "dr", "drs", "ir", "prof", "sh", "mh", "kk", "yth",
    "jl", "gg", "rt", "rw", "kab", "kec", "kel", "prov", "u", "d", "a", "n",
    "s", "t", "tgl", "psl", "ay", "huruf", "jo", "cq",
}

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])[\s\n]+")


def tokenize(text: str, stopwords: Set[str] | None = None) -> List[str]:
    """Lowercase word tokens, hyphenated compounds preserved.

    >>> tokenize("Undang-Undang Nomor 8 Tahun 1999")
    ['undang-undang', 'nomor', '8', 'tahun', '1999']
    """
    if not text:
        return []

    tokens = [m.group(0).lower() for m in _TOKEN_RE.finditer(str(text))]
    if stopwords:
        tokens = [t for t in tokens if t not in stopwords]
    return tokens


def tokenize_for_bm25(text: str, stopwords: Set[str] | None = None) -> List[str]:
    """BM25 tokens: hyphenated compounds are indexed whole *and* split.

    "undang-undang" is emitted alongside "undang" so a query for either form
    matches, which plain whole-token indexing would miss.
    """
    words = tokenize(text, stopwords=stopwords)
    expanded: List[str] = []
    for word in words:
        expanded.append(word)
        if "-" in word:
            parts = [p for p in word.split("-") if p]
            # Reduplication ("hak-hak") adds nothing by splitting into two
            # identical halves, so only expand genuine compounds.
            if len(set(parts)) > 1:
                expanded.extend(parts)
    return expanded


def split_sentences(text: str) -> List[str]:
    """Split into sentences without needing NLTK's punkt data.

    Handles the abbreviation-plus-period case that a naive ``split('.')`` gets
    wrong ("Pasal 5 ayat (1) UU No. 8 Tahun 1999 ..." is one sentence).
    """
    if not text:
        return []

    text = " ".join(str(text).split())
    if not text:
        return []

    pieces = _SENTENCE_END_RE.split(text)

    merged: List[str] = []
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        if merged and _ends_with_abbreviation(merged[-1]):
            merged[-1] = f"{merged[-1]} {piece}"
        else:
            merged.append(piece)

    return merged


def _ends_with_abbreviation(sentence: str) -> bool:
    match = re.search(r"(\w+)\.$", sentence)
    if not match:
        return False
    word = match.group(1).lower()
    # A single initial ("A.") or a known abbreviation is not a full stop.
    return word in _ABBREVIATIONS or len(word) == 1
