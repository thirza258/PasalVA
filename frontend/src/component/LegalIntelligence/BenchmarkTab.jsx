import React, { useState } from "react";
import { runLegalBenchmark } from "../../lib/api";

export default function BenchmarkTab() {
  const [isRunning, setIsRunning] = useState(false);
  const [benchmarkResult, setBenchmarkResult] = useState(null);
  const [error, setError] = useState(null);
  const [sampleCount, setSampleCount] = useState(8);

  const handleRun = async () => {
    setIsRunning(true);
    setError(null);
    try {
      const data = await runLegalBenchmark(sampleCount);
      setBenchmarkResult(data);
    } catch (err) {
      setError(err.message || "Gagal menjalankan evaluasi benchmark.");
    } finally {
      setIsRunning(false);
    }
  };

  const metrics = benchmarkResult?.metrics;

  return (
    <div className="space-y-6">
      {/* Benchmark Description & Controls */}
      <div className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 shadow">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-3">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <span>📊</span> Indonesian Legal RAG Benchmark (ILR-Bench)
            </h2>
            <p className="text-xs text-slate-400">
              Evaluasi empiris multi-kategori: Direct Retrieval, Multi-Hop, Temporal Validity, Legal Conflict, dan Insufficient Evidence Abstention.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 text-xs text-slate-300">
              <span>Jumlah Sampel:</span>
              <select
                value={sampleCount}
                onChange={(e) => setSampleCount(Number(e.target.value))}
                className="bg-slate-900 border border-slate-600 rounded-lg px-2 py-1 text-emerald-400 font-mono text-xs"
              >
                <option value={3}>3 Sampel (Cepat)</option>
                <option value={5}>5 Sampel (Standar)</option>
                <option value={8}>8 Sampel (Penuh)</option>
              </select>
            </div>

            <button
              onClick={handleRun}
              disabled={isRunning}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium text-xs rounded-xl transition shadow flex items-center gap-2 cursor-pointer whitespace-nowrap"
            >
              {isRunning ? (
                <>
                  <svg className="animate-spin h-3.5 w-3.5 text-white" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Mengevaluasi...</span>
                </>
              ) : (
                <>
                  <span>▶️</span>
                  <span>Jalankan Evaluasi Benchmark</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Metrics Scorecards */}
      {metrics && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 text-center">
            <div className="text-[11px] text-slate-400">Recall@K</div>
            <div className="text-2xl font-bold text-emerald-400 mt-1">
              {(metrics.recall_at_k * 100).toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Ketepatan Temu Balik</div>
          </div>

          <div className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 text-center">
            <div className="text-[11px] text-slate-400">Precision@K</div>
            <div className="text-2xl font-bold text-cyan-400 mt-1">
              {(metrics.precision_at_k * 100).toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Kepadatan Bukti</div>
          </div>

          <div className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 text-center">
            <div className="text-[11px] text-slate-400">MRR</div>
            <div className="text-2xl font-bold text-blue-400 mt-1">
              {metrics.mrr.toFixed(3)}
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Mean Reciprocal Rank</div>
          </div>

          <div className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 text-center">
            <div className="text-[11px] text-slate-400">Temporal Validity</div>
            <div className="text-2xl font-bold text-purple-400 mt-1">
              {(metrics.temporal_validity_accuracy * 100).toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Deteksi Pencabutan</div>
          </div>

          <div className="bg-slate-800/90 border border-slate-700 rounded-xl p-4 text-center">
            <div className="text-[11px] text-slate-400">Faithfulness</div>
            <div className="text-2xl font-bold text-amber-400 mt-1">
              {(metrics.citation_faithfulness * 100).toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Keselarasan Sitasi</div>
          </div>
        </div>
      )}

      {/* Sample-by-sample Results Table */}
      {benchmarkResult?.sample_results && (
        <div className="bg-slate-800/90 border border-slate-700 rounded-2xl p-5 shadow overflow-hidden">
          <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2">
            <span>📋</span> Rincian Hasil Pengujian per Sampel ({benchmarkResult.sample_results.length} Kasus)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="bg-slate-900/80 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-700">
                <tr>
                  <th className="p-2.5">ID / Kategori</th>
                  <th className="p-2.5">Pertanyaan Hukum</th>
                  <th className="p-2.5 text-center">Recall@K</th>
                  <th className="p-2.5 text-center">MRR</th>
                  <th className="p-2.5 text-center">Status Temporal</th>
                  <th className="p-2.5 text-right">Durasi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-700/60 font-sans">
                {benchmarkResult.sample_results.map((sample, idx) => (
                  <tr key={idx} className="hover:bg-slate-700/30 transition">
                    <td className="p-2.5 font-mono text-emerald-400 whitespace-nowrap">
                      <div>{sample.id}</div>
                      <span className="text-[9px] px-1.5 py-0.5 bg-slate-900 rounded text-slate-400 border border-slate-700 font-sans">
                        {sample.category}
                      </span>
                    </td>
                    <td className="p-2.5 text-slate-200 max-w-xs">{sample.question}</td>
                    <td className="p-2.5 text-center font-mono">
                      {(sample.recall * 100).toFixed(0)}%
                    </td>
                    <td className="p-2.5 text-center font-mono">
                      {sample.mrr.toFixed(2)}
                    </td>
                    <td className="p-2.5 text-center">
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                        sample.temporal_validity === "verified"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}>
                        {sample.temporal_validity}
                      </span>
                    </td>
                    <td className="p-2.5 text-right font-mono text-slate-400">
                      {sample.elapsed_ms} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
