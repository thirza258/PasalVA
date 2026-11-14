import React, { useState } from "react";
import { analyzeLegalQuestion, synthesizeSpeech } from "../../lib/api";

const PRESET_QUERIES = [
  {
    label: "PHK Penolakan Mutasi",
    query: "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?",
  },
  {
    label: "Pencemaran KUHP Baru vs Lama",
    query: "Apakah Pasal 310 KUHP lama tentang pencemaran nama baik masih berlaku pada akhir tahun 2026?",
  },
  {
    label: "Klausula Baku Sepihak",
    query: "Apakah klausula baku pada struk pembelian yang menyatakan barang tidak dapat ditukar sah menurut hukum?",
  },
  {
    label: "Perhitungan Pesangon PP 35/2021",
    query: "Bagaimana hak uang pesangon dan kompensasi bagi pekerja yang mengalami PHK karena efisiensi perusahaan?",
  },
];

export default function LegalAssistantTab() {
  const [query, setQuery] = useState("");
  const [asOfDate, setAsOfDate] = useState("2026-11-14");
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [activeStep, setActiveStep] = useState(null);
  const [isSpeaking, setIsSpeaking] = useState(false);

  const handleRunAnalysis = async (queryText = query) => {
    const q = (queryText || "").trim();
    if (!q) return;
    setIsLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await analyzeLegalQuestion(q, { asOfDate });
      setResult(data);
    } catch (err) {
      setError(err.message || "Gagal melakukan analisis hukum.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSpeak = async (textToSpeak) => {
    if (!textToSpeak) return;
    try {
      setIsSpeaking(true);
      const audioBlob = await synthesizeSpeech(textToSpeak.slice(0, 500));
      const audioUrl = URL.createObjectURL(audioBlob);
      const audio = new Audio(audioUrl);
      audio.onended = () => setIsSpeaking(false);
      audio.onerror = () => setIsSpeaking(false);
      audio.play();
    } catch (err) {
      console.warn("TTS fallback speech:", err);
      if ("speechSynthesis" in window) {
        const utterance = new SpeechSynthesisUtterance(textToSpeak.slice(0, 300));
        utterance.lang = "id-ID";
        utterance.onend = () => setIsSpeaking(false);
        window.speechSynthesis.speak(utterance);
      } else {
        setIsSpeaking(false);
      }
    }
  };

  return (
    <div className="space-y-6">
      {/* Search & Query Builder Section */}
      <div className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 shadow-lg backdrop-blur">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <span>🏛️</span> Konsultasi & Riset Hukum Multi-Agen
            </h2>
            <p className="text-xs text-slate-400">
              Analisis terstruktur dengan pelacakan hierarki, audit keabsahan temporal, dan sitasi tingkat pasal.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs bg-slate-900/60 border border-slate-700 px-3 py-1.5 rounded-lg text-slate-300">
            <span>📅 Tanggal Keberlakuan:</span>
            <input
              type="date"
              value={asOfDate}
              onChange={(e) => setAsOfDate(e.target.value)}
              className="bg-slate-800 text-emerald-400 font-mono px-2 py-0.5 rounded border border-slate-600 focus:outline-none"
            />
          </div>
        </div>

        {/* Input box */}
        <div className="relative">
          <textarea
            rows={3}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tuliskan pertanyaan hukum kompleks dalam Bahasa Indonesia (contoh: Apakah perusahaan boleh melakukan PHK sepihak bila karyawan menolak mutasi ke luar kota?)..."
            className="w-full bg-slate-900/90 border border-slate-600 rounded-xl p-3 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 focus:outline-none transition"
          />
          <div className="flex justify-between items-center mt-3">
            <div className="flex flex-wrap gap-1.5 text-xs">
              <span className="text-slate-400 self-center mr-1">Preset Cepat:</span>
              {PRESET_QUERIES.map((preset, idx) => (
                <button
                  key={idx}
                  onClick={() => {
                    setQuery(preset.query);
                    handleRunAnalysis(preset.query);
                  }}
                  className="px-2.5 py-1 bg-slate-700/60 hover:bg-slate-700 text-slate-300 hover:text-white rounded-lg border border-slate-600/60 transition"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <button
              onClick={() => handleRunAnalysis()}
              disabled={isLoading || !query.trim()}
              className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium text-sm rounded-xl transition shadow flex items-center gap-2 cursor-pointer"
            >
              {isLoading ? (
                <>
                  <svg className="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Menganalisis (5 Tahap)...</span>
                </>
              ) : (
                <>
                  <span>🚀</span>
                  <span>Jalankan Penalaran Hukum</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-4 rounded-xl text-sm">
          <strong>Terjadi Kesalahan:</strong> {error}
        </div>
      )}

      {/* Multi-Agent Reasoning Trace & Progress */}
      {result?.traces && (
        <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-5 shadow">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3 flex items-center gap-2">
            <span>⚙️</span> Pelacakan Proses Multi-Agen (LegalGraphRAG Architecture)
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
            {result.traces.map((trace, idx) => {
              const isSelected = activeStep === idx;
              return (
                <div
                  key={idx}
                  onClick={() => setActiveStep(isSelected ? null : idx)}
                  className={`p-3 rounded-xl border transition cursor-pointer text-left ${
                    isSelected
                      ? "bg-emerald-950/60 border-emerald-500"
                      : "bg-slate-900/60 border-slate-700 hover:border-slate-600"
                  }`}
                >
                  <div className="text-[10px] font-bold text-emerald-400 uppercase">
                    Tahap {trace.stage}: {trace.role}
                  </div>
                  <div className="text-xs font-semibold text-white mt-0.5 truncate">
                    {trace.name}
                  </div>
                  <div className="text-[10px] text-slate-400 mt-1">
                    Klik untuk detail
                  </div>
                </div>
              );
            })}
          </div>

          {/* Active Step Inspector */}
          {activeStep !== null && result.traces[activeStep] && (
            <div className="mt-4 p-4 bg-slate-900 border border-emerald-500/30 rounded-xl text-xs font-mono text-slate-300">
              <div className="font-bold text-emerald-400 mb-2">
                Detail Output Tahap {result.traces[activeStep].stage} ({result.traces[activeStep].role}):
              </div>
              <pre className="overflow-x-auto whitespace-pre-wrap max-h-60 text-slate-300">
                {JSON.stringify(result.traces[activeStep].details, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* Verification & Conflict Alert Banner */}
      {result?.verification && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-4">
            <div className="text-xs text-slate-400">Status Alat Bukti</div>
            <div className="text-base font-bold text-white mt-1 capitalize flex items-center gap-2">
              <span className={`h-2.5 w-2.5 rounded-full ${
                result.verification.evidence_status === "sufficient" ? "bg-emerald-400" :
                result.verification.evidence_status === "conflicting" ? "bg-amber-400" : "bg-rose-400"
              }`}></span>
              {result.verification.evidence_status}
            </div>
            <div className="text-xs text-slate-400 mt-1">
              Cakupan Isu: {(result.verification.coverage * 100).toFixed(0)}%
            </div>
          </div>

          <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-4">
            <div className="text-xs text-slate-400">Audit Temporal (Keberlakuan)</div>
            <div className="text-base font-bold text-white mt-1 capitalize flex items-center gap-2">
              <span className={`h-2.5 w-2.5 rounded-full ${
                result.verification.temporal_validity === "verified" ? "bg-emerald-400" : "bg-amber-400"
              }`}></span>
              {result.verification.temporal_validity}
            </div>
            <div className="text-xs text-slate-400 mt-1">
              Sebagai per: {asOfDate}
            </div>
          </div>

          <div className="bg-slate-800/80 border border-slate-700 rounded-xl p-4">
            <div className="text-xs text-slate-400">Waktu Pemrosesan</div>
            <div className="text-base font-bold text-white mt-1">
              {result.elapsed_ms} ms
            </div>
            <div className="text-xs text-slate-400 mt-1">
              Sumber terverifikasi: {result.sources?.length || 0} pasal
            </div>
          </div>
        </div>
      )}

      {/* Warnings & Statutory Conflicts */}
      {result?.verification?.source_conflicts?.length > 0 && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4 text-xs text-amber-200 space-y-2">
          <div className="font-bold flex items-center gap-2 text-amber-300">
            <span>⚠️</span> Terdeteksi Konflik Peraturan / Asas Lex Posterior:
          </div>
          {result.verification.source_conflicts.map((c, i) => (
            <div key={i} className="pl-4 border-l-2 border-amber-500/50">
              <span className="font-semibold">{c.type}:</span> {c.description}
            </div>
          ))}
        </div>
      )}

      {/* Structured Legal Analysis Display */}
      {result?.answer && (
        <div className="bg-slate-800/90 border border-slate-700 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between border-b border-slate-700 pb-4">
            <h3 className="text-lg font-bold text-white flex items-center gap-2">
              <span>📜</span> Opini Hukum Terverifikasi (Indonesian Legal Intelligence Opinion)
            </h3>
            <button
              onClick={() => handleSpeak(result.answer)}
              disabled={isSpeaking}
              className="text-xs px-3 py-1.5 bg-slate-700 hover:bg-slate-600 text-slate-200 rounded-lg border border-slate-600 flex items-center gap-1.5 transition cursor-pointer"
            >
              <span>{isSpeaking ? "🔊 Berbicara..." : "🔈 Dengarkan Jawaban"}</span>
            </button>
          </div>

          {/* Formatted Markdown Analysis */}
          <div className="prose prose-invert prose-emerald max-w-none text-slate-200 text-sm leading-relaxed space-y-4">
            {result.answer.split("\n\n").map((para, i) => {
              if (para.startsWith("###") || para.startsWith("1.") || para.startsWith("2.") || para.startsWith("3.")) {
                return (
                  <h4 key={i} className="text-base font-bold text-emerald-400 mt-4 border-l-2 border-emerald-500 pl-3">
                    {para.replace(/###/g, "").trim()}
                  </h4>
                );
              }
              if (para.startsWith("- ") || para.startsWith("* ")) {
                return (
                  <ul key={i} className="list-disc pl-5 space-y-1 text-slate-300">
                    {para.split("\n").map((item, j) => (
                      <li key={j}>{item.replace(/^[-*]\s*/, "")}</li>
                    ))}
                  </ul>
                );
              }
              return <p key={i}>{para}</p>;
            })}
          </div>

          {/* Verifiable Sources & Citations */}
          {result?.sources && result.sources.length > 0 && (
            <div className="border-t border-slate-700 pt-5">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-3 flex items-center gap-2">
                <span>📚</span> Sumber Hukum & Bukti Terverifikasi ({result.sources.length} Rujukan)
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {result.sources.map((src, i) => (
                  <div key={i} className="bg-slate-900/80 border border-slate-700 rounded-xl p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-white truncate max-w-[70%]">
                        {src.title || src.doc_id}
                      </span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        src.status === "berlaku"
                          ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                          : "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                      }`}>
                        {src.status}
                      </span>
                    </div>
                    <div className="text-slate-400 italic font-mono text-[11px]">
                      {src.citation}
                    </div>
                    {src.text_excerpt && (
                      <div className="text-slate-300 line-clamp-2 bg-slate-950/60 p-2 rounded border border-slate-800 text-[11px]">
                        "{src.text_excerpt}"
                      </div>
                    )}
                    {src.warnings?.length > 0 && (
                      <div className="text-amber-400 text-[10px]">
                        ⚠️ {src.warnings[0]}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
