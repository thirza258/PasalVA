"""Temporal legal verification.

A research date is a legal parameter, not a UI detail. This service
reconstructs each provision's state as of the selected date and refuses to
treat future-effective or revoked text as current. It prefers explicit
``effective_from``/``effective_until`` metadata, then the knowledge graph, and
only then the coarse ``status`` field.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from services.legal_graph import LegalKnowledgeGraph, RelationType
from services.rag_service import RetrievalResult

logger = logging.getLogger(__name__)


def parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        # Indonesian statute dates are commonly written dd-mm-yyyy.
        for fmt in ("%d-%m-%Y", "%d/%m/%Y"):
            try:
                from datetime import datetime

                return datetime.strptime(text[:10], fmt).date()
            except ValueError:
                continue
    return None


@dataclass
class TemporalItem:
    doc_id: str
    citation: str
    status: str
    in_force: bool
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    reason: str = ""
    amendment_chain: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "citation": self.citation,
            "status": self.status,
            "in_force": self.in_force,
            "effective_from": self.effective_from,
            "effective_until": self.effective_until,
            "reason": self.reason,
            "amendment_chain": self.amendment_chain,
        }


@dataclass
class TemporalReport:
    as_of_date: str
    status: str  # verified, outdated_warning, unverified
    checked: int
    currently_in_force: int
    outdated: int
    future_effective: int
    revoked: int
    items: List[TemporalItem] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "as_of_date": self.as_of_date,
            "status": self.status,
            "checked": self.checked,
            "currently_in_force": self.currently_in_force,
            "outdated": self.outdated,
            "future_effective": self.future_effective,
            "revoked": self.revoked,
            "warnings": self.warnings,
            "items": [i.to_dict() for i in self.items],
        }


class TemporalVerificationAgent:
    """Checks effective, amendment and revocation dates against the research date."""

    def __init__(self, graph: Optional[LegalKnowledgeGraph] = None):
        self.graph = graph

    def verify(
        self,
        evidence: Sequence[RetrievalResult],
        as_of_date: Optional[str] = None,
    ) -> TemporalReport:
        target = parse_date(as_of_date) or date.today()
        target_text = target.isoformat()
        items: List[TemporalItem] = []
        warnings: List[str] = []
        outdated = future = revoked = in_force = 0

        for result in evidence:
            meta = result.metadata or {}
            doc_id = result.doc_id
            citation = result.citation()
            status = str(meta.get("status") or "berlaku").lower()
            effective_from = meta.get("effective_from")
            effective_until = meta.get("effective_until")
            reason = ""
            is_in_force = True
            chain: List[str] = []

            # Graph state can supply dates the retrieval metadata lacks. An
            # article id need not equal the regulation node id in the graph,
            # so resolve by instrument number/year as a fallback.
            node = self.graph.get_node(doc_id) if self.graph else None
            if node is None and self.graph and meta.get("number") and meta.get("year"):
                number = str(meta.get("number")).strip()
                year = str(meta.get("year")).strip()
                candidates = [
                    candidate
                    for candidate in self.graph.snapshot_nodes()
                    if str(candidate.number or "").strip() == number
                    and str(candidate.year or "").strip() == year
                    and str(getattr(candidate.type, "value", candidate.type))
                    == "regulation"
                ]
                if candidates:
                    node = candidates[0]
            if node:
                effective_from = effective_from or node.effective_date
                if not effective_until:
                    effective_until = node.properties.get("sunset_date")
                if not effective_until:
                    for edge in (self.graph.adjacency.get(doc_id, []) if self.graph else []):
                        if edge.relation in (
                            RelationType.REPEALED_BY,
                            RelationType.SUPERSEDES,
                        ):
                            successor = self.graph.get_node(edge.target_id) if self.graph else None
                            effective_until = edge.effective_date or (
                                successor.effective_date if successor else None
                            )
                            if effective_until:
                                break
                parent_id = node.properties.get("parent")
                if parent_id:
                    amendment = self.graph.amendment_chain(parent_id)
                    chain = [n.get("label", n.get("id", "")) for n in amendment.get("chain", [])]
                    current = amendment.get("current_state") or {}
                    if current.get("status") == "dicabut" and parent_id != current.get("id"):
                        # The parent was superseded; only mark unverified when
                        # the retrieved provision itself has no independent
                        # effective date.
                        pass

            start = parse_date(str(effective_from) if effective_from else None)
            end = parse_date(str(effective_until) if effective_until else None)

            if start and target < start:
                is_in_force = False
                future += 1
                reason = (
                    f"Belum berlaku pada {target_text}; mulai berlaku {start.isoformat()}."
                )
            elif end and target > end:
                is_in_force = False
                if status == "dicabut":
                    revoked += 1
                    reason = (
                        f"Telah dicabut sebelum {target_text}; berakhir "
                        f"{end.isoformat()}."
                    )
                else:
                    outdated += 1
                    reason = (
                        f"Tidak berlaku pada {target_text}; berakhir "
                        f"{end.isoformat()}."
                    )
            elif status == "dicabut" and end and target <= end:
                # Historical research: the regulation was in force before its
                # revocation date even though its present status is revoked.
                in_force += 1
                reason = (
                    f"Berlaku secara historis pada {target_text}; dicabut setelah "
                    f"{end.isoformat()}."
                )
            elif status == "dicabut":
                is_in_force = False
                revoked += 1
                reason = (
                    f"Berstatus dicabut dan tidak dapat diperlakukan sebagai hukum "
                    f"yang berlaku pada {target_text}."
                )
            elif status == "diubah":
                # Amended text can remain partly valid, but it is never
                # presented as unambiguous current law without checking.
                warnings.append(
                    f"{citation} telah diubah; periksa ketentuan peralihan."
                )
            else:
                in_force += 1

            items.append(
                TemporalItem(
                    doc_id=doc_id,
                    citation=citation,
                    status=status,
                    in_force=is_in_force,
                    effective_from=str(effective_from) if effective_from else None,
                    effective_until=str(effective_until) if effective_until else None,
                    reason=reason,
                    amendment_chain=chain,
                )
            )

        if not evidence:
            state = "unverified"
        elif outdated or future or revoked or warnings:
            state = "outdated_warning"
        else:
            state = "verified"

        if future:
            warnings.append(
                f"{future} ketentuan belum berlaku pada tanggal penelitian {target_text}."
            )
        if revoked:
            warnings.append(
                f"{revoked} ketentuan berstatus dicabut pada tanggal penelitian {target_text}."
            )

        return TemporalReport(
            as_of_date=target_text,
            status=state,
            checked=len(evidence),
            currently_in_force=in_force,
            outdated=outdated,
            future_effective=future,
            revoked=revoked,
            items=items,
            warnings=warnings,
        )


def state_at_date(
    graph: LegalKnowledgeGraph,
    node_id: str,
    as_of_date: str,
) -> Dict[str, Any]:
    """Reconstruct a node's graph state at a date."""
    node = graph.get_node(node_id)
    if node is None:
        return {"status": "unknown", "reason": "node not found"}
    target = parse_date(as_of_date) or date.today()
    start = parse_date(node.effective_date)
    if start and target < start:
        return {
            "status": "future",
            "node": node.to_dict(),
            "reason": f"effective from {start.isoformat()}",
        }
    for edge in graph.adjacency.get(node_id, []):
        if edge.relation in (RelationType.REPEALED_BY, RelationType.SUPERSEDES):
            successor = graph.get_node(edge.target_id)
            successor_start = parse_date(
                edge.effective_date or (successor.effective_date if successor else None)
            )
            if successor_start is None or target >= successor_start:
                return {
                    "status": "superseded",
                    "node": node.to_dict(),
                    "superseded_by": successor.to_dict() if successor else None,
                    "effective_date": edge.effective_date,
                }
            return {
                "status": "berlaku_historis",
                "node": node.to_dict(),
                "superseded_by": successor.to_dict() if successor else None,
                "revoked_at": successor_start.isoformat(),
                "reason": "Penelitian dilakukan sebelum pencabutan.",
            }
    return {"status": node.status, "node": node.to_dict()}