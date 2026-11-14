import React, { useState } from "react";
import { checkCompliance } from "../../lib/api";

const PRESET_SCENARIOS = [
  {
    title: "PHK Tanpa Peringatan Tertulis",
    scenario: "Perusahaan memberhentikan secara lisan seorang staf senior karena menolak ditempatkan di cabang luar pulau secara mendadak. Manajemen menolak memberikan uang pesangon dengan dalih karyawan telah membangkang instruksi pimpinan.",
  },
  {
    title: "Klausula Eksonerasi Struk Belanja",
    scenario: "Perjanjian jual beli mencantumkan klausul baku: 'Barang yang telah dibeli tidak dapat ditukar atau dikembalikan dalam kondisi apapun, dan penjual dibebaskan dari segala tuntutan cacat tersembunyi.'",
  },
  {
    title: "Postingan Kritik Konsumen di Media Sosial",
    scenario: "Seorang konsumen mengunggah video review yang menceritakan pengalaman buruknya mengenai makanan yang basi di sebuah restoran ternama dengan menyertakan bukti foto. Pihak restoran mengancam akan mempolisikannya dengan Pasal 27 ayat 3 UU ITE dan Pasal 310 KUHP.",
  },
];

export default function ComplianceTab() {
  const [scenarioText, setScenarioText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const handleRunCompliance = async (text = scenarioText) => {
    const textToRun = (text || "").trim();
    if (!textToRun) return;
    setIsLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await checkCompliance(textToRun);
      setResult(data);
    } catch (err) {
      setError(err.message || "Gagal menjalankan analisis kepatuhan hukum.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Input Section */}
      <div className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 shadow">
        <h2 className="text-lg font-bold text-white flex items-center gap-2 mb-1">
          <span>⚖️</span> Uji Kepatuhan Kasus & Kontrak (Case Compliance Analyzer)
        </h2>
        <p className="text-xs text-slate-400 mb-4">
          Masukkan uraian fakta kasus atau klausul kontrak untuk mengidentifikasi potensi pelanggaran hukum perundang-undangan Indonesia.
        </p>

        <textarea
          rows={4}
          value={scenarioText}
          onChange={(e) => setScenarioText(e.target.value)}
          placeholder="Tuliskan atau tempel klausul kontrak / skenario kasus nyata di sini..."
          className="w-full bg-slate-900 border border-slate-600 rounded-xl p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500"
        />

        <div className="flex flex-col sm:flex-row justify-between items-center gap-3 mt-3">
          <div className="flex flex-wrap gap-1.5 text-xs">
            <span className="text-slate-400 self-center mr-1">Contoh Skenario:</span>
            {PRESET_SCENARIOS.map((item, idx) => (
              <button
                key={idx}
                onClick={() => {
                  setScenarioText(item.scenario);
                  handleRunCompliance(item.scenario);
                }}
                className="px-2.5 py-1 bg-slate-700/60 hover:bg-slate-700 text-slate-300 hover:text-white rounded-lg border border-slate-600/60 transition cursor-pointer"
              >
                {item.title}
              </button>
            ))}
          </div>

          <button
            onClick={() => handleRunCompliance()}
            disabled={isLoading || !scenarioText.trim()}
            className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium text-sm rounded-xl transition shadow flex items-center gap-2 cursor-pointer whitespace-nowrap"
          >
            {isLoading ? (
              <>
                <svg className="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                </svg>
                <span>Menganalisis Kepatuhan...</span>
              </>
            ) : (
              <>
                <span>🔍</span>
                <span>Analisis Kepatuhan Hukum</span>
              </>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Compliance Results */}
      {result?.compliance_opinion && (
        <div className="bg-slate-800/90 border border-slate-700 rounded-2xl p-6 shadow-xl space-y-5">
          <div className="border-b border-slate-700 pb-3 flex items-center justify-between">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <span>📋</span> Hasil Penilaian Kepatuhan & Risiko Hukum
            </h3>
            <span className={`px-2.5 py-0.5 rounded text-xs font-bold uppercase ${
              result.verification?.evidence_status === "sufficient"
                ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                : "bg-amber-500/20 text-amber-300 border border-amber-500/30"
            }`}>
              Audit: {result.verification?.evidence_status || "Selesai"}
            </span>
          </div>

          <div className="prose prose-invert prose-emerald max-w-none text-slate-200 text-sm leading-relaxed space-y-3 font-sans">
            {result.compliance_opinion.split("\n\n").map((para, i) => {
              if (para.startsWith("###") || para.startsWith("1.") || para.startsWith("2.") || para.startsWith("3.")) {
                return (
                  <h4 key={i} className="text-sm font-bold text-emerald-400 mt-3 border-l-2 border-emerald-500 pl-3">
                    {para.replace(/###/g, "").trim()}
                  </h4>
                );
              }
              return <p key={i}>{para}</p>;
            })}
          </div>

          {result?.applicable_sources?.length > 0 && (
            <div className="border-t border-slate-700 pt-4">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">
                Pasal & Yurisprudensi Rujukan:
              </h4>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                {result.applicable_sources.map((src, i) => (
                  <div key={i} className="bg-slate-900 p-2.5 rounded-lg border border-slate-700">
                    <span className="font-semibold text-white block">{src.title}</span>
                    <span className="text-emerald-400 font-mono text-[11px]">{src.citation}</span>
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
