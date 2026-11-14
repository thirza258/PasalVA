import React, { useEffect, useState } from "react";
import { getLegalKnowledgeGraph } from "../../lib/api";

const RELATION_COLORS = {
  AMENDS: "bg-amber-500/20 text-amber-300 border-amber-500/30",
  REPEALS: "bg-rose-500/20 text-rose-300 border-rose-500/30",
  IMPLEMENTS: "bg-blue-500/20 text-blue-300 border-blue-500/30",
  INTERPRETS: "bg-purple-500/20 text-purple-300 border-purple-500/30",
  REFERENCES: "bg-slate-500/20 text-slate-300 border-slate-500/30",
  RELATED_TO: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
};

export default function KnowledgeGraphTab() {
  const [graphData, setGraphData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedRelation, setSelectedRelation] = useState("ALL");
  const [selectedNode, setSelectedNode] = useState(null);

  useEffect(() => {
    let ignore = false;
    async function fetchGraph() {
      try {
        setIsLoading(true);
        const data = await getLegalKnowledgeGraph();
        if (!ignore) {
          setGraphData(data);
          if (data.nodes?.length > 0) {
            setSelectedNode(data.nodes[0]);
          }
        }
      } catch (err) {
        if (!ignore) setError(err.message || "Gagal memuat graf pengetahuan hukum.");
      } finally {
        if (!ignore) setIsLoading(false);
      }
    }
    fetchGraph();
    return () => {
      ignore = true;
    };
  }, []);

  const stats = graphData?.stats || {
    total_nodes: 0,
    total_edges: 0,
    regulations: 0,
    articles: 0,
    court_decisions: 0,
    concepts: 0,
  };

  const relations = [
    "ALL",
    "AMENDS",
    "REPEALS",
    "IMPLEMENTS",
    "INTERPRETS",
    "RELATED_TO",
  ];

  const filteredEdges = (graphData?.edges || []).filter((edge) => {
    if (selectedRelation === "ALL") return true;
    return edge.relation === selectedRelation;
  });

  return (
    <div className="space-y-6">
      {/* Overview Stat Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Total Entitas</div>
          <div className="text-xl font-bold text-white mt-1">{stats.total_nodes}</div>
        </div>
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Hubungan Hukum</div>
          <div className="text-xl font-bold text-emerald-400 mt-1">{stats.total_edges}</div>
        </div>
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Undang-Undang & PP</div>
          <div className="text-xl font-bold text-blue-400 mt-1">{stats.regulations}</div>
        </div>
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Ketentuan Pasal</div>
          <div className="text-xl font-bold text-cyan-400 mt-1">{stats.articles}</div>
        </div>
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Putusan MA / MK</div>
          <div className="text-xl font-bold text-purple-400 mt-1">{stats.court_decisions}</div>
        </div>
        <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-center">
          <div className="text-[11px] text-slate-400">Konsep Doktrin</div>
          <div className="text-xl font-bold text-amber-400 mt-1">{stats.concepts}</div>
        </div>
      </div>

      {/* Relation Type Filter */}
      <div className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 shadow">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <span>🕸️</span> Graf Hubungan Peraturan Perundang-undangan
            </h3>
            <p className="text-xs text-slate-400">
              Menghubungkan amandemen (AMENDS), pencabutan (REPEALS), peraturan pelaksana (IMPLEMENTS), dan putusan pengadilan (INTERPRETS).
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {relations.map((rel) => (
              <button
                key={rel}
                onClick={() => setSelectedRelation(rel)}
                className={`px-3 py-1 text-xs rounded-lg font-medium transition cursor-pointer ${
                  selectedRelation === rel
                    ? "bg-emerald-600 text-white font-semibold shadow"
                    : "bg-slate-700/60 text-slate-300 hover:text-white"
                }`}
              >
                {rel}
              </button>
            ))}
          </div>
        </div>
      </div>

      {isLoading && (
        <div className="text-center py-12 text-slate-400 text-sm">
          Memuat graf relasi hukum...
        </div>
      )}

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Relational Edge Visualizer Cards */}
      {!isLoading && !error && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredEdges.map((edge, idx) => {
            const sourceNode = graphData.nodes?.find((n) => n.id === edge.source);
            const targetNode = graphData.nodes?.find((n) => n.id === edge.target);
            const relColor = RELATION_COLORS[edge.relation] || "bg-slate-700 text-slate-300";

            return (
              <div
                key={idx}
                className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 shadow space-y-3 hover:border-slate-600 transition"
              >
                <div className="flex items-center justify-between">
                  <span className={`text-[11px] font-bold uppercase px-2.5 py-0.5 rounded-full border ${relColor}`}>
                    {edge.relation}
                  </span>
                  <span className="text-[10px] text-slate-400 font-mono">
                    Edge #{idx + 1}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2 text-xs">
                  {/* Source Node */}
                  <div className="flex-1 bg-slate-900 p-2.5 rounded-lg border border-slate-700">
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">
                      {sourceNode?.type || "Sumber"}
                    </span>
                    <span className="font-semibold text-white truncate block">
                      {sourceNode?.label || edge.source}
                    </span>
                    <span className={`text-[9px] uppercase font-bold ${
                      sourceNode?.status === "berlaku" ? "text-emerald-400" : "text-amber-400"
                    }`}>
                      {sourceNode?.status || ""}
                    </span>
                  </div>

                  <span className="text-slate-500 text-sm">➔</span>

                  {/* Target Node */}
                  <div className="flex-1 bg-slate-900 p-2.5 rounded-lg border border-slate-700">
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">
                      {targetNode?.type || "Target"}
                    </span>
                    <span className="font-semibold text-white truncate block">
                      {targetNode?.label || edge.target}
                    </span>
                    <span className={`text-[9px] uppercase font-bold ${
                      targetNode?.status === "berlaku" ? "text-emerald-400" : "text-amber-400"
                    }`}>
                      {targetNode?.status || ""}
                    </span>
                  </div>
                </div>

                {edge.description && (
                  <div className="text-[11px] text-slate-300 bg-slate-950/60 p-2 rounded border border-slate-800">
                    {edge.description}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
