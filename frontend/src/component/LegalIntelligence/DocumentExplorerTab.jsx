import React, { useEffect, useState } from "react";
import { getHierarchicalDocuments } from "../../lib/api";

export default function DocumentExplorerTab() {
  const [documents, setDocuments] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filterType, setFilterType] = useState("ALL");
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedDoc, setSelectedDoc] = useState(null);

  useEffect(() => {
    let ignore = false;
    async function fetchDocs() {
      try {
        setIsLoading(true);
        const data = await getHierarchicalDocuments();
        if (!ignore) {
          setDocuments(data.documents || []);
          if (data.documents?.length > 0) {
            setSelectedDoc(data.documents[0]);
          }
        }
      } catch (err) {
        if (!ignore) setError(err.message || "Gagal memuat dokumen perundang-undangan.");
      } finally {
        if (!ignore) setIsLoading(false);
      }
    }
    fetchDocs();
    return () => {
      ignore = true;
    };
  }, []);

  const types = ["ALL", ...new Set(documents.map((d) => d.instrument_type).filter(Boolean))];

  const filteredDocs = documents.filter((doc) => {
    const matchesType = filterType === "ALL" || doc.instrument_type === filterType;
    const term = searchTerm.toLowerCase();
    const matchesSearch =
      !term ||
      doc.instrument_title?.toLowerCase().includes(term) ||
      doc.article?.toLowerCase().includes(term) ||
      doc.chapter?.toLowerCase().includes(term) ||
      doc.text?.toLowerCase().includes(term);
    return matchesType && matchesSearch;
  });

  return (
    <div className="space-y-6">
      {/* Header & Filter Bar */}
      <div className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 shadow">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <span>📜</span> Penjelajah Dokumen Hukum Hierarkis (LawRAG Structure)
            </h2>
            <p className="text-xs text-slate-400">
              Eksplorasi ketentuan perundang-undangan, bab, pasal, ayat, dan yurisprudensi dengan konteks utuh.
            </p>
          </div>
          <div className="text-xs bg-slate-900/60 border border-slate-700 px-3 py-1.5 rounded-lg text-emerald-400 font-mono">
            {filteredDocs.length} ketentuan ditemukan
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            placeholder="Cari berdasarkan nama undang-undang, pasal, bab, atau kata kunci..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="flex-1 bg-slate-900 border border-slate-600 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500"
          />

          <div className="flex items-center gap-1 overflow-x-auto pb-1">
            {types.map((t) => (
              <button
                key={t}
                onClick={() => setFilterType(t)}
                className={`px-3 py-1.5 text-xs rounded-lg font-medium transition cursor-pointer whitespace-nowrap ${
                  filterType === t
                    ? "bg-emerald-600 text-white font-semibold"
                    : "bg-slate-700/60 text-slate-300 hover:text-white hover:bg-slate-700"
                }`}
              >
                {t}
              </button>
            ))}
          </div>
        </div>
      </div>

      {isLoading && (
        <div className="text-center py-12 text-slate-400 text-sm">
          Memuat korpus perundang-undangan hierarkis...
        </div>
      )}

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Main Split View: Left List, Right Detail */}
      {!isLoading && !error && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Document List */}
          <div className="lg:col-span-5 space-y-2 max-h-[700px] overflow-y-auto pr-1">
            {filteredDocs.map((doc) => {
              const isSelected = selectedDoc?.id === doc.id;
              return (
                <div
                  key={doc.id}
                  onClick={() => setSelectedDoc(doc)}
                  className={`p-4 rounded-xl border text-left transition cursor-pointer ${
                    isSelected
                      ? "bg-emerald-950/40 border-emerald-500 shadow-md"
                      : "bg-slate-800/60 border-slate-700 hover:border-slate-600 hover:bg-slate-800"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-900 text-emerald-400 border border-slate-700">
                      {doc.instrument_type} No. {doc.number} Th {doc.year}
                    </span>
                    <span
                      className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded ${
                        doc.status === "berlaku"
                          ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                          : doc.status === "diubah"
                          ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                          : "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                      }`}
                    >
                      {doc.status}
                    </span>
                  </div>

                  <h3 className="text-sm font-bold text-white mt-2 leading-tight">
                    {doc.instrument_title}
                  </h3>

                  <div className="text-xs font-semibold text-emerald-300 mt-1">
                    {doc.article} {doc.paragraph}
                  </div>

                  {doc.chapter && (
                    <div className="text-[11px] text-slate-400 mt-0.5 line-clamp-1">
                      {doc.chapter}
                    </div>
                  )}

                  <p className="text-xs text-slate-300 line-clamp-2 mt-2 font-light">
                    {doc.text}
                  </p>
                </div>
              );
            })}
          </div>

          {/* Right: Detailed Inspection Panel */}
          <div className="lg:col-span-7 bg-slate-800/90 border border-slate-700 rounded-2xl p-6 shadow-xl sticky top-24">
            {selectedDoc ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-700 pb-3">
                  <div>
                    <span className="text-xs font-mono text-emerald-400">
                      ID: {selectedDoc.id}
                    </span>
                    <h3 className="text-base font-bold text-white mt-1">
                      {selectedDoc.instrument_title}
                    </h3>
                  </div>
                  <span
                    className={`text-xs font-bold uppercase px-2.5 py-1 rounded-full ${
                      selectedDoc.status === "berlaku"
                        ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                        : selectedDoc.status === "diubah"
                        ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                        : "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                    }`}
                  >
                    Status: {selectedDoc.status}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs bg-slate-900/60 p-3 rounded-xl border border-slate-700/60">
                  <div>
                    <span className="text-slate-400">Bab / Bagian:</span>
                    <div className="font-medium text-slate-200 mt-0.5">
                      {selectedDoc.chapter || "Ketentuan Umum"}
                    </div>
                  </div>
                  <div>
                    <span className="text-slate-400">Ketentuan Spesifik:</span>
                    <div className="font-medium text-emerald-300 mt-0.5">
                      {selectedDoc.article} {selectedDoc.paragraph}
                    </div>
                  </div>
                  <div>
                    <span className="text-slate-400">Tingkat Otoritas:</span>
                    <div className="font-medium text-slate-200 mt-0.5 uppercase">
                      {selectedDoc.source_authority}
                    </div>
                  </div>
                  <div>
                    <span className="text-slate-400">Tautan Resmi:</span>
                    <div className="mt-0.5">
                      <a
                        href={selectedDoc.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-emerald-400 hover:underline truncate block"
                      >
                        {selectedDoc.source_url || "peraturan.bpk.go.id"} ↗
                      </a>
                    </div>
                  </div>
                </div>

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">
                    Teks Hukum Resmi (Statutory Text)
                  </h4>
                  <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 text-slate-200 text-sm leading-relaxed whitespace-pre-wrap font-serif">
                    {selectedDoc.text}
                  </div>
                </div>

                <div className="bg-slate-900/40 p-3 rounded-xl border border-slate-800 text-xs text-slate-400">
                  <strong>Sitasi Standar:</strong> {selectedDoc.citation}
                </div>
              </div>
            ) : (
              <div className="text-center py-12 text-slate-400 text-sm">
                Pilih dokumen di sebelah kiri untuk melihat rincian pasal.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
