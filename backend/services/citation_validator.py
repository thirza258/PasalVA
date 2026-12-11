"""Deterministic final citation validation.

Runs after generation, before a response leaves the API. It checks:

* every cited instrument/article can be found in the retrieved evidence or the
  legal document store;
* quoted statutory text actually occurs in a supplied source;
* the answer does not introduce a plausible-looking but nonexistent instrument;
* revoked sources are not silently presented as current law.

This is deliberately not another LLM call. A model cannot be the authority on
whether its own citations exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from services.legal_graph import LegalKnowledgeGraph
from services.rag_service import RetrievalResult

INSTRUMENT_RE = re.compile(
    r"\b(?P<kind>Undang-Undang|UU|Peraturan\s+Pemerintah|PP|Peraturan\s+Presiden|"
    r"Perpres|Peraturan\s+Menteri|Permen|Putusan\s+(?:MA|MK))\s*"
    r"(?:No\.?|Nomor)?\s*(?P<number>\d+[A-Za-z0-9./\- ]*?)\s*(?:Tahun|/)\s*(?P<year>\d{4})",
    re.IGNORECASE,
)
ARTICLE_RE = re.compile(
    r"\bPasal\s+\d+[A-Za-z]?(?:\s+ayat\s*\(?\d+\)?)?",
    re.IGNORECASE,
)
QUOTED_RE = re.compile(r"[“\"]([^”\"\n]{30,400})[”\"]")
SUSPICIOUS_PASAL_RE = re.compile(r"\bPasal\s+(\d{1,4})[A-Za-z]?\b", re.IGNORECASE)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _canonical_instrument(kind: str, number: str, year: str) -> str:
    kind = re.sub(r"\s+", " ", kind.strip())
    number = number.strip(" .")
    return f"{kind.upper()} {number}/{year}"


def _canonical_kind(kind: str) -> str:
    normalized = re.sub(r"\s+", " ", kind.strip()).upper()
    return {
        "UNDANG-UNDANG": "UU",
        "PERATURAN PEMERINTAH": "PP",
        "PERATURAN PRESIDEN": "PERPRES",
        "PERATURAN MENTERI": "PERMEN",
        "PUTUSAN MA": "PUTUSAN MA",
        "PUTUSAN MK": "PUTUSAN MK",
    }.get(normalized, normalized)


@dataclass
class CitationReference:
    raw: str
    kind: str
    number: str
    year: str
    matched: bool = False
    matched_doc_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw": self.raw,
            "kind": self.kind,
            "number": self.number,
            "year": self.year,
            "matched": self.matched,
            "matched_doc_ids": self.matched_doc_ids,
        }


@dataclass
class CitationValidationReport:
    valid: bool
    citation_precision: float
    citation_recall: float
    unsupported_quotes: List[str] = field(default_factory=list)
    unmatched_citations: List[Dict[str, Any]] = field(default_factory=list)
    fabricated_instruments: List[str] = field(default_factory=list)
    revoked_presented_as_current: List[str] = field(default_factory=list)
    matched_citations: List[Dict[str, Any]] = field(default_factory=list)
    sanitized_answer: str = ""
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "citation_precision": round(self.citation_precision, 3),
            "citation_recall": round(self.citation_recall, 3),
            "unsupported_quotes": self.unsupported_quotes,
            "unmatched_citations": self.unmatched_citations,
            "fabricated_instruments": self.fabricated_instruments,
            "revoked_presented_as_current": self.revoked_presented_as_current,
            "matched_citations": self.matched_citations,
            "notes": self.notes,
            "sanitized_answer": self.sanitized_answer,
        }


class FinalCitationValidator:
    """Validates generated legal citations against available evidence."""

    def __init__(
        self,
        graph: Optional[LegalKnowledgeGraph] = None,
        document_catalog: Optional[Iterable[Any]] = None,
    ):
        self.graph = graph
        self.document_catalog = list(document_catalog or [])

    def validate(
        self,
        answer: str,
        evidence: Sequence[RetrievalResult],
        *,
        as_of_date: str = "",
    ) -> CitationValidationReport:
        evidence_corpus = _normalise(
            " ".join(
                f"{r.document} {r.citation()} {r.metadata.get('title', '')} "
                f"{r.metadata.get('type', '')} {r.metadata.get('number', '')} "
                f"{r.metadata.get('year', '')} {r.metadata.get('article', '')}"
                for r in evidence
            )
        )
        source_corpus = _normalise(
            " ".join(self._plain_text(doc) for doc in self.document_catalog)
        )
        known_instruments = self._known_instruments(evidence)
        graph_instruments = self._graph_instruments()

        references: List[CitationReference] = []
        for match in INSTRUMENT_RE.finditer(answer):
            ref = CitationReference(
                raw=match.group(0).strip(),
                kind=re.sub(r"\s+", " ", match.group("kind")).strip(),
                number=match.group("number").strip(),
                year=match.group("year"),
            )
            ref.matched = self._instrument_matches(
                ref, known_instruments, graph_instruments, evidence_corpus, source_corpus
            )
            ref.matched_doc_ids = self._matching_doc_ids(ref, evidence)
            references.append(ref)

        articles = [m.group(0) for m in ARTICLE_RE.finditer(answer)]
        article_matches = 0
        unmatched_articles: List[str] = []
        for article in articles:
            token = _normalise(article)
            if token in evidence_corpus or token in source_corpus:
                article_matches += 1
            else:
                unmatched_articles.append(article)

        unsupported_quotes: List[str] = []
        for quote in QUOTED_RE.findall(answer):
            q = _normalise(quote)
            if q and q not in evidence_corpus and q not in source_corpus:
                unsupported_quotes.append(quote[:240])

        total_refs = len(references) + len(articles)
        matched_refs = sum(1 for ref in references if ref.matched) + article_matches
        precision = matched_refs / total_refs if total_refs else 1.0
        recall = self._citation_recall(references, evidence)

        fabricated = [
            ref.raw
            for ref in references
            if not ref.matched and not self._looks_like_known_number(ref, graph_instruments)
        ]
        revoked_warnings = self._revoked_presented_as_current(answer, evidence, as_of_date)
        unmatched = [
            ref.to_dict() for ref in references if not ref.matched
        ] + [{"raw": article, "kind": "article", "matched": False} for article in unmatched_articles]

        has_explicit_citation = bool(references or articles)
        valid = (
            not fabricated
            and not unsupported_quotes
            and not revoked_warnings
            and precision >= 0.60
            # A definitive legal answer without any explicit citation does not
            # meet the evidence contract.
            and (has_explicit_citation or not answer.strip())
        )
        notes: List[str] = []
        if not references and not articles:
            notes.append("Jawaban tidak memuat sitasi eksplisit.")
        if unsupported_quotes:
            notes.append("Kutipan teks tidak ditemukan dalam bukti yang diberikan.")
        if fabricated:
            notes.append("Sitasi peraturan tidak dapat dicocokkan dengan bukti.")
        if revoked_warnings:
            notes.append("Peraturan dicabut disajikan tanpa peringatan temporal.")

        sanitized = self._sanitize(answer, references, articles, unmatched_articles, unsupported_quotes)
        return CitationValidationReport(
            valid=valid,
            citation_precision=precision,
            citation_recall=recall,
            unsupported_quotes=unsupported_quotes,
            unmatched_citations=unmatched,
            fabricated_instruments=fabricated,
            revoked_presented_as_current=revoked_warnings,
            matched_citations=[ref.to_dict() for ref in references if ref.matched],
            sanitized_answer=sanitized,
            notes=notes,
        )

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def _plain_text(doc: Any) -> str:
        if isinstance(doc, str):
            return doc
        citation = ""
        if hasattr(doc, "full_citation"):
            try:
                citation = str(doc.full_citation())
            except Exception:
                citation = ""
        for attr in ("text", "document", "title"):
            value = getattr(doc, attr, None)
            if value:
                return f"{citation} {value}"
        if citation:
            return citation
        if isinstance(doc, dict):
            return " ".join(str(v) for v in doc.values() if isinstance(v, (str, int, float)))
        return ""

    def _known_instruments(self, evidence: Sequence[RetrievalResult]) -> set[str]:
        known: set[str] = set()
        for result in evidence:
            meta = result.metadata
            kind = str(meta.get("type", "")).upper()
            number = str(meta.get("number", "")).strip()
            year = str(meta.get("year", "")).strip()
            if kind and number and year:
                known.add(_normalise(f"{kind} {number}/{year}"))
                known.add(_normalise(f"{kind} {number} tahun {year}"))
            if meta.get("title"):
                known.add(_normalise(str(meta["title"])))
        return known

    def _graph_instruments(self) -> Dict[str, Dict[str, Any]]:
        if not self.graph:
            return {}
        instruments: Dict[str, Dict[str, Any]] = {}
        for node in self.graph.snapshot_nodes():
            if node.number and node.year:
                key = f"{node.number}/{node.year}".upper()
                instruments[key] = node.to_dict()
            instruments.setdefault(node.id.upper(), node.to_dict())
        return instruments

    @staticmethod
    def _looks_like_known_number(
        ref: CitationReference, graph_instruments: Dict[str, Dict[str, Any]]
    ) -> bool:
        key = f"{ref.number.strip()}/{ref.year}".upper()
        return key in graph_instruments

    def _instrument_matches(
        self,
        ref: CitationReference,
        known: set[str],
        graph_instruments: Dict[str, Dict[str, Any]],
        evidence_corpus: str,
        source_corpus: str,
    ) -> bool:
        canonical_kind = _canonical_kind(ref.kind)
        candidates = {
            _normalise(f"{ref.kind} {ref.number} {ref.year}"),
            _normalise(f"{ref.kind} {ref.number}/{ref.year}"),
            _normalise(f"{canonical_kind} {ref.number} {ref.year}"),
            _normalise(f"{canonical_kind} {ref.number}/{ref.year}"),
            _normalise(f"{ref.number}/{ref.year}"),
        }
        compact = _normalise(f"{ref.number}/{ref.year}")
        if candidates & known:
            return True
        if f"{ref.number}/{ref.year}".upper() in graph_instruments:
            return True
        return compact in evidence_corpus or compact in source_corpus

    @staticmethod
    def _matching_doc_ids(
        ref: CitationReference, evidence: Sequence[RetrievalResult]
    ) -> List[str]:
        number = _normalise(ref.number)
        year = ref.year
        matches = []
        for result in evidence:
            meta = result.metadata
            if (
                str(meta.get("number", "")).strip() == ref.number.strip()
                and str(meta.get("year", "")).strip() == year
            ):
                matches.append(result.doc_id)
        return matches

    @staticmethod
    def _citation_recall(
        references: Sequence[CitationReference], evidence: Sequence[RetrievalResult]
    ) -> float:
        if not evidence:
            return 1.0
        cited_evidence = {
            doc_id
            for ref in references
            for doc_id in ref.matched_doc_ids
        }
        if not cited_evidence:
            return 0.0
        return min(1.0, len(cited_evidence) / max(len(evidence), 1))

    @staticmethod
    def _revoked_presented_as_current(
        answer: str, evidence: Sequence[RetrievalResult], as_of_date: str
    ) -> List[str]:
        answer_norm = _normalise(answer)
        warnings: List[str] = []
        for result in evidence:
            status = str(result.metadata.get("status", "")).lower()
            if status not in {"dicabut", "revoked"}:
                continue
            meta = result.metadata
            number = str(meta.get("number", "")).strip()
            year = str(meta.get("year", "")).strip()
            year_ok = not as_of_date or as_of_date >= f"{year}-01-01"
            if year_ok and number and year:
                pattern = re.compile(
                    rf"\b{re.escape(number)}\s*(?:/|tahun)\s*{re.escape(year)}\b",
                    re.IGNORECASE,
                )
                matches = list(pattern.finditer(answer_norm))
                if matches:
                    disclosed = False
                    for match in matches:
                        window = answer_norm[
                            max(0, match.start() - 240) : match.end() + 300
                        ]
                        if any(
                            word in window
                            for word in (
                                "dicabut",
                                "tidak berlaku",
                                "tidak lagi berlaku",
                                "digantikan",
                                "telah diganti",
                            )
                        ):
                            disclosed = True
                            break
                    if not disclosed:
                        warnings.append(result.citation())
        return warnings

    @staticmethod
    def _sanitize(
        answer: str,
        references: Sequence[CitationReference],
        articles: Sequence[str],
        unmatched_articles: Sequence[str],
        unsupported_quotes: Sequence[str],
    ) -> str:
        sanitized = answer
        for ref in references:
            if not ref.matched:
                sanitized = sanitized.replace(
                    ref.raw, f"[rujukan tidak terverifikasi: {ref.raw}]"
                )
        for article in unmatched_articles:
            # Replace only if the article is not part of a larger instrument
            # reference already handled above.
            if article not in sanitized:
                continue
            sanitized = sanitized.replace(
                article, f"[pasal tidak terverifikasi: {article}]", 1
            )
        for quote in unsupported_quotes:
            sanitized = sanitized.replace(
                f'"{quote}"', f'"[kutipan tidak ditemukan dalam sumber: {quote[:80]}...]"'
            )
            sanitized = sanitized.replace(
                f'“{quote}”', f'"[kutipan tidak ditemukan dalam sumber: {quote[:80]}...]"'
            )
        return sanitized