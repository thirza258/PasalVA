"""Platform overview, readiness and data-source status.

Every number returned here comes from a live backend component or a persisted
record. There are no hardcoded dashboard values.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.config import get_settings
from core.observability import observability
from services.hierarchical_retriever import get_hierarchical_store
from services.history_service import get_history_service
from services.ingestion_service import get_ingestion_service
from services.legal_graph import get_legal_graph
from services.model_registry import get_model_registry

logger = logging.getLogger(__name__)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PlatformService:
    def __init__(self):
        self.settings = get_settings()

    # -- dependency probes --------------------------------------------------

    def dependencies(self) -> Dict[str, Any]:
        settings = self.settings
        registry = get_model_registry()
        roles = {r.role: r for r in registry.roles()}
        components: Dict[str, Dict[str, Any]] = {
            "llm_provider": {
                "status": "ok"
                if roles["adjudicator"].configured
                else "unconfigured",
                "detail": (
                    f"{settings.LLM_PROVIDER} / {roles['adjudicator'].model}"
                ),
                "critical": False,
            },
            "embedding_service": {
                "status": "configured",
                "detail": settings.DENSE_EMBEDDING_MODEL,
                "critical": True,
            },
            "reranker": {
                "status": "configured",
                "detail": settings.RERANKER_MODEL,
                "critical": False,
            },
            "bm25_index": {
                "status": "on_demand",
                "detail": "Dibangun ulang saat corpus berubah.",
                "critical": False,
            },
            "pasal_api": {
                "status": "configured" if settings.PASAL_API_KEY else "unconfigured",
                "detail": "PASAL_API_KEY" if settings.PASAL_API_KEY else "Tanpa kunci API",
                "critical": False,
            },
        }
        # Vector store: attempt a lightweight count, never construct models.
        try:
            from services.chroma_service import ChromaService

            service = ChromaService(collection_name=settings.DENSE_RAG_COLLECTION)
            count = service.get_collection_count()
            components["vector_database"] = {
                "status": "ok" if count > 0 else "empty",
                "detail": f"{count} dokumen di {settings.DENSE_RAG_COLLECTION}",
                "count": count,
                "critical": True,
            }
        except Exception as exc:
            components["vector_database"] = {
                "status": "unreachable",
                "detail": type(exc).__name__,
                "critical": True,
            }

        try:
            hierarchy = get_hierarchical_store()
            components["hierarchical_store"] = {
                "status": "ok" if hierarchy.nodes else "empty",
                "detail": f"{len(hierarchy.nodes)} ketentuan hierarkis",
                "critical": True,
            }
        except Exception as exc:
            components["hierarchical_store"] = {
                "status": "unreachable",
                "detail": type(exc).__name__,
                "critical": True,
            }

        critical_ok = all(
            c["status"] not in {"unreachable", "error"}
            for c in components.values()
            if c.get("critical")
        )
        return {
            "status": "ready" if critical_ok else "degraded",
            "checked_at": _iso_now(),
            "components": components,
        }

    # -- overview -----------------------------------------------------------

    def overview(self) -> Dict[str, Any]:
        hierarchy = get_hierarchical_store()
        graph = get_legal_graph()
        ingestion = get_ingestion_service()
        history = get_history_service()
        model_registry = get_model_registry()

        ingestion_dashboard = ingestion.dashboard()
        hierarchy_stats = hierarchy.stats()
        graph_export = graph.export_graph_for_ui()
        dependencies = self.dependencies()
        sessions = history.list_sessions(limit=8)
        benchmark_runs = self._benchmark_runs()
        traces = observability.snapshot()

        return {
            "generated_at": _iso_now(),
            "statistics": {
                "indexed_regulations": hierarchy_stats["total_instruments"],
                "indexed_articles": hierarchy_stats["articles"],
                "total_provisions": hierarchy_stats["total_provisions"],
                "active_legal_sources": sum(
                    1
                    for source in ingestion.list_sources()
                    if source.get("enabled") and source.get("status") == "available"
                ),
                "configured_data_sources": len(ingestion.list_sources()),
                "graph_nodes": graph_export["stats"]["total_nodes"],
                "graph_relationships": graph_export["stats"]["total_edges"],
                "graph_verified_edges": graph_export["stats"]["verified_edges"],
                "last_successful_ingestion": ingestion_dashboard.get(
                    "last_successful_sync"
                ),
                "corpus_freshness_seconds": ingestion_dashboard.get(
                    "corpus_freshness_seconds"
                ),
                "vector_documents": dependencies["components"]["vector_database"].get(
                    "count", 0
                ),
                "retrieval_pipeline_health": dependencies["status"],
            },
            "ingestion": {
                key: value
                for key, value in ingestion_dashboard.items()
                if key not in {"jobs", "hierarchy"}
            },
            "recent_activity": {
                "research_sessions": sessions,
                "recent_regulations": self._recent_regulations(hierarchy),
                "benchmark_runs": benchmark_runs[:5],
                "pipeline_executions": traces["recent_executions"][:5],
            },
            "system_health": {
                "status": dependencies["status"],
                "components": dependencies["components"],
            },
            "models": {
                "selected_provider": model_registry.settings.LLM_PROVIDER,
                "roles": [r.to_dict() for r in model_registry.roles()],
            },
            "data_provenance": {
                "seed_provisions": hierarchy_stats["seed_provisions"],
                "verified_provisions": hierarchy_stats["verified_provisions"],
                "graph_demonstration_data": graph_export.get("demonstration_data", True),
                "note": (
                    "Data bawaan ditandai demonstration/seed. Hanya data hasil "
                    "ingesti resmi yang ditandai verified."
                ),
            },
        }

    def _recent_regulations(self, hierarchy) -> List[Dict[str, Any]]:
        seen: set[str] = set()
        recent = []
        for node in reversed(hierarchy.snapshot_nodes()):
            if node.instrument_id in seen:
                continue
            seen.add(node.instrument_id)
            recent.append(
                {
                    "instrument_id": node.instrument_id,
                    "title": node.instrument_title,
                    "type": node.instrument_type,
                    "number": node.number,
                    "year": node.year,
                    "status": node.status,
                    "article": node.article,
                    "data_origin": node.metadata.get("data_origin", "seed"),
                    "node_id": node.id,
                }
            )
            if len(recent) >= 6:
                break
        return recent

    def _benchmark_runs(self) -> List[Dict[str, Any]]:
        try:
            from services.benchmark_service import BenchmarkEvaluator

            return BenchmarkEvaluator(legal_service=None).list_runs(limit=10)
        except Exception:
            return []

    def data_sources(self) -> Dict[str, Any]:
        ingestion = get_ingestion_service()
        return {
            "sources": ingestion.list_sources(),
            "provenance_policy": {
                "primary_legislation": "Teks resmi dari portal perundang-undangan.",
                "implementing_regulations": "PP/Perpres/Permen yang mengeksekusi UU.",
                "court_decisions": "Putusan MA/MK, ditandai sebagai precedent.",
                "secondary_commentary": "Komentar/ringkasan sekunder, bukan teks resmi.",
                "ai_interpretation": "Interpretasi AI, selalu dilabeli terpisah.",
            },
        }

    def monitoring(self) -> Dict[str, Any]:
        observability_snapshot = observability.snapshot()
        return {
            "generated_at": _iso_now(),
            "requests": observability_snapshot["requests"],
            "pipeline": observability_snapshot["pipeline"],
            "provider_failures": observability_snapshot["provider_failures"],
            "recent_requests": observability_snapshot["recent_requests"],
            "recent_executions": observability_snapshot["recent_executions"],
            "stage_contracts": [],
            "model_roles": [r.to_dict() for r in get_model_registry().roles()],
            "privacy": {
                "logs_prompts": False,
                "logs_api_keys": False,
                "retains_legal_text_in_metrics": False,
            },
        }


_platform_service: Optional[PlatformService] = None
_platform_service_lock = threading.Lock()


def get_platform_service() -> PlatformService:
    global _platform_service
    if _platform_service is None:
        with _platform_service_lock:
            if _platform_service is None:
                _platform_service = PlatformService()
    return _platform_service


def reset_platform_service() -> None:
    global _platform_service
    _platform_service = None