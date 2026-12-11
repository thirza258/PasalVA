import { useState } from "react";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  DataList,
  EmptyState,
  ErrorState,
  LoadingBlock,
  PageHeader,
  SectionHeading,
  Spinner,
  StatCard,
  StatusDot,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import { compareBenchmarks, getBenchmarkHistory, getBenchmarkRun, runLegalBenchmark } from "../lib/api";
import { formatDate, titleCase } from "../lib/format";

const RETRIEVAL_METRICS = [
  ["recall_at_k", "Recall@K"],
  ["precision_at_k", "Precision@K"],
  ["mrr", "MRR"],
  ["ndcg_at_k", "nDCG@K"],
  ["hit_rate_at_k", "Hit Rate@K"],
  ["instrument_recall", "Recall instrumen"],
];

const ANSWER_METRICS = [
  ["faithfulness", "Faithfulness"],
  ["citation_precision", "Presisi sitasi"],
  ["citation_recall", "Recall sitasi"],
  ["answer_relevance", "Relevansi jawaban"],
  ["evidence_coverage", "Cakupan bukti"],
  ["unsupported_claim_rate", "Klaim tak didukung"],
  ["abstention_accuracy", "Akurasi abstain"],
  ["temporal_validity_accuracy", "Akurasi temporal"],
  ["conflict_detection_accuracy", "Deteksi konflik"],
];

function MetricGrid({ metrics, definitions }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
      {definitions.map(([key, label]) => {
        const value = metrics?.[key];
        const isRate = typeof value === "number" && value <= 1;
        return (
          <div key={key} className="rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
            <div className="text-[9px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{label}</div>
            <div className="mt-1 text-xl font-bold" style={{ color: value === null || value === undefined ? "var(--muted)" : "var(--ink)" }}>
              {value === null || value === undefined ? "—" : isRate ? `${(value * 100).toFixed(1)}%` : value}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default function BenchmarkPage() {
  const { success, error: toastError } = useToast();
  const [maxSamples, setMaxSamples] = useState("5");
  const [baselineId, setBaselineId] = useState("");
  const [run, setRun] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedHistory, setSelectedHistory] = useState(null);
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [comparison, setComparison] = useState(null);
  const [comparisonError, setComparisonError] = useState(null);
  const historyQuery = useAsyncData(() => getBenchmarkHistory({ limit: 30 }), [run?.run_id]);
  const runs = historyQuery.data?.runs || [];

  const execute = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await runLegalBenchmark(
        maxSamples === "all" ? null : Number(maxSamples),
        { baselineRunId: baselineId || undefined },
      );
      setRun(data);
      success(`Benchmark selesai: ${data.total_samples} sampel.`);
    } catch (err) {
      setError(err);
      toastError(err.message || "Benchmark gagal dijalankan.");
    } finally {
      setIsLoading(false);
    }
  };

  const compare = async () => {
    if (!leftId || !rightId || leftId === rightId) {
      setComparisonError(new Error("Pilih dua run yang berbeda."));
      return;
    }
    setComparisonError(null);
    try {
      setComparison(await compareBenchmarks(leftId, rightId));
    } catch (err) {
      setComparisonError(err);
    }
  };

  const openHistoryRun = async (runId) => {
    try {
      setSelectedHistory(await getBenchmarkRun(runId));
    } catch (err) {
      toastError(err.message);
    }
  };

  const displayed = selectedHistory || run;
  const regression = run?.regression;

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="ILR-Bench"
        title="Benchmark & Evaluasi"
        description="Evaluasi retrieval dan kualitas jawaban secara terpisah, dengan dataset, corpus, konfigurasi, commit, dan timestamp yang tercatat."
        actions={
          <div className="flex items-center gap-2">
            <select className="select w-auto" value={maxSamples} onChange={(event) => setMaxSamples(event.target.value)} aria-label="Jumlah sampel">
              <option value="1">1 sampel</option>
              <option value="3">3 sampel</option>
              <option value="5">5 sampel</option>
              <option value="8">8 sampel</option>
              <option value="all">Semua</option>
            </select>
            <button type="button" className="btn btn-primary btn-xs" onClick={execute} disabled={isLoading}>
              {isLoading ? <Spinner size={14} /> : <Icon name="play" size={14} />}
              {isLoading ? "Menjalankan..." : "Jalankan benchmark"}
            </button>
          </div>
        }
      />

      {error && <div className="mb-4"><ErrorState error={error} onRetry={execute} /></div>}

      {isLoading && (
        <Card className="mb-4">
          <div className="flex items-center gap-3">
            <Spinner size={20} />
            <div>
              <div className="text-xs font-semibold" style={{ color: "var(--ink)" }}>Menjalankan ILR-Bench</div>
              <p className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                Setiap sampel menjalankan pipeline lengkap. Proses dapat memakan waktu lebih lama pada mode non-mock.
              </p>
            </div>
          </div>
        </Card>
      )}

      {!displayed && !isLoading && (
        <Card className="mb-4">
          <EmptyState
            icon="benchmark"
            title="Belum ada hasil benchmark"
            description="Jalankan subset ILR-Bench untuk mengukur Recall@K, MRR, nDCG, presisi sitasi, abstention, temporal, dan conflict detection."
          />
        </Card>
      )}

      {displayed && (
        <>
          <Card className="mb-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="accent">{displayed.dataset_version ? `dataset ${displayed.dataset_version}` : "dataset —"}</Badge>
                  <Badge tone="neutral">{displayed.total_samples} sampel</Badge>
                  <Badge tone={regression?.status === "regressed" ? "danger" : regression?.status === "passed" ? "success" : "neutral"}>
                    regresi {regression?.status || "n/a"}
                  </Badge>
                </div>
                <h2 className="mt-2 text-sm font-bold" style={{ color: "var(--ink)" }}>{displayed.run_id}</h2>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[10px]" style={{ color: "var(--muted)" }}>
                  <span>{formatDate(displayed.finished_at, { includeTime: true })}</span>
                  <span>·</span>
                  <span className="font-mono">corpus {displayed.corpus_version || "—"}</span>
                  <span>·</span>
                  <span className="font-mono">commit {displayed.git_commit?.slice(0, 10) || "—"}</span>
                </div>
              </div>
              <div className="flex gap-1.5">
                {run && selectedHistory && (
                  <button type="button" className="btn btn-secondary btn-xs" onClick={() => setSelectedHistory(null)}>
                    <Icon name="chevronLeft" size={12} /> Kembali ke run saat ini
                  </button>
                )}
                <button type="button" className="btn btn-secondary btn-xs" onClick={historyQuery.reload}>
                  <Icon name="refresh" size={12} /> Riwayat
                </button>
              </div>
            </div>
            {regression?.regressions?.length > 0 && (
              <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "color-mix(in srgb, var(--danger) 30%, transparent)", background: "var(--danger-soft)" }}>
                <div className="flex items-center gap-2 text-[11px] font-bold" style={{ color: "var(--danger)" }}>
                  <Icon name="alert" size={14} /> Regresi kualitas terdeteksi
                </div>
                <div className="mt-1.5 space-y-1">
                  {regression.regressions.map((item) => (
                    <div key={item.metric} className="text-[10px]" style={{ color: "var(--ink-soft)" }}>
                      {titleCase(item.metric)}: {item.baseline} → {item.current} (Δ {item.delta}, ambang {item.threshold})
                    </div>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <SectionHeading title="Evaluasi retrieval" description="Dense, sparse, hybrid, dan graph dinilai dari bukti yang benar-benar dikembalikan." icon="search" />
              <MetricGrid metrics={displayed.metrics} definitions={RETRIEVAL_METRICS} />
              {displayed.retrieval_channels && Object.keys(displayed.retrieval_channels).length > 0 && (
                <div className="mt-3">
                  <div className="label">Evaluasi kanal independen</div>
                  <div className="space-y-1">
                    {Object.entries(displayed.retrieval_channels).map(([channel, data]) => (
                      <div key={channel} className="flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-[10px]" style={{ borderColor: "var(--border)" }}>
                        <span style={{ color: "var(--ink-soft)" }}>{titleCase(channel)}</span>
                        <span style={{ color: "var(--muted)" }}>Recall {((data.recall_at_k || 0) * 100).toFixed(1)}% · MRR {(data.mrr || 0).toFixed(3)} · Hit {((data.hit_rate_at_k || 0) * 100).toFixed(0)}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {displayed.metrics?.retrieval_channel_breakdown && (
                <div className="mt-3">
                  <div className="label">Per kanal retrieval</div>
                  <div className="space-y-1">
                    {Object.entries(displayed.metrics.retrieval_channel_breakdown).map(([channel, data]) => (
                      <div key={channel} className="flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-[10px]" style={{ borderColor: "var(--border)" }}>
                        <span style={{ color: "var(--ink-soft)" }}>{channel}</span>
                        <span style={{ color: "var(--muted)" }}>{data.retrieved} retrieved · hit {data.expected_hits} · {Math.round((data.hit_rate || 0) * 100)}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>
            <Card>
              <SectionHeading title="Evaluasi jawaban" description="Kualitas sitasi, grounding, abstention, dan penalaran temporal diukur terpisah." icon="fileText" />
              <MetricGrid metrics={displayed.metrics} definitions={ANSWER_METRICS} />
              <div className="mt-3 text-[10px]" style={{ color: "var(--muted)" }}>
                {displayed.metrics?.samples_with_errors || 0} sampel mengalami error eksekusi.
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Card>
              <SectionHeading title="Metrik per kategori" icon="layers" />
              {displayed.category_metrics && Object.keys(displayed.category_metrics).length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="table">
                    <thead><tr><th>Kategori</th><th>Recall</th><th>MRR</th><th>Faith.</th><th>Abstain</th></tr></thead>
                    <tbody>
                      {Object.entries(displayed.category_metrics).map(([category, metrics]) => (
                        <tr key={category}>
                          <td style={{ color: "var(--ink-soft)" }}>{titleCase(category)}</td>
                          <td>{((metrics.recall_at_k || 0) * 100).toFixed(1)}%</td>
                          <td>{(metrics.mrr || 0).toFixed(3)}</td>
                          <td>{((metrics.faithfulness || 0) * 100).toFixed(0)}%</td>
                          <td>{((metrics.abstention_accuracy || 0) * 100).toFixed(0)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyState icon="benchmark" title="Tidak ada metrik kategori" />}
            </Card>
            <Card>
              <SectionHeading title="Reproduksibilitas" description="Semua informasi yang diperlukan untuk mengulang evaluasi." icon="info" />
              <DataList
                columns={1}
                items={[
                  ["Run ID", displayed.run_id],
                  ["Dataset", displayed.dataset_version],
                  ["Corpus", displayed.corpus_version],
                  ["Git commit", displayed.git_commit],
                  ["Model", displayed.configuration?.llm_model],
                  ["Provider", displayed.configuration?.llm_provider],
                  ["Embedding", displayed.configuration?.embedding_model],
                  ["Reranker", displayed.configuration?.reranker_model],
                  ["Fusion", displayed.configuration?.fusion_mode],
                  ["Pipeline", (displayed.configuration?.pipeline || []).join(" → ")],
                ]}
              />
            </Card>
          </div>

          <Card className="mt-4">
            <SectionHeading title="Hasil per sampel" description="Rincian dapat diperiksa untuk menemukan regresi atau kegagalan abstain." icon="benchmark" />
            <div className="overflow-x-auto">
              <table className="table">
                <thead>
                  <tr>
                    <th>ID / kategori</th>
                    <th>Recall</th>
                    <th>MRR</th>
                    <th>nDCG</th>
                    <th>Faithfulness</th>
                    <th>Sitasi</th>
                    <th>Abstain</th>
                    <th>Temporal</th>
                  </tr>
                </thead>
                <tbody>
                  {(displayed.sample_results || []).map((sample) => (
                    <tr key={sample.id}>
                      <td>
                        <div className="text-[11px] font-semibold" style={{ color: "var(--ink)" }}>{sample.id}</div>
                        <div className="text-[9px]" style={{ color: "var(--muted)" }}>{titleCase(sample.category)}</div>
                      </td>
                      <td>{((sample.metrics?.recall_at_k || 0) * 100).toFixed(0)}%</td>
                      <td>{(sample.metrics?.mrr || 0).toFixed(3)}</td>
                      <td>{((sample.metrics?.ndcg_at_k || 0) * 100).toFixed(0)}%</td>
                      <td>{sample.metrics?.faithfulness ? "ya" : "tidak"}</td>
                      <td>{(sample.metrics?.citation_precision || 0).toFixed(2)}</td>
                      <td>{sample.abstained ? "ya" : "tidak"}</td>
                      <td>
                        {sample.metrics?.temporal_validity_accuracy === null || sample.metrics?.temporal_validity_accuracy === undefined
                          ? "—"
                          : sample.metrics.temporal_validity_accuracy ? "lulus" : "gagal"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <SectionHeading title="Riwayat run" description="Pilih run untuk melihat detail atau membandingkan." icon="history" />
          {historyQuery.isLoading && <LoadingBlock lines={5} />}
          {historyQuery.error && <ErrorState error={historyQuery.error} onRetry={historyQuery.reload} compact />}
          {!historyQuery.isLoading && runs.length === 0 && <EmptyState icon="benchmark" title="Belum ada run tersimpan" />}
          <div className="max-h-[360px] space-y-1.5 overflow-y-auto scroll-thin">
            {runs.map((item) => (
              <button
                key={item.run_id}
                type="button"
                className="flex w-full items-center justify-between gap-2 rounded-lg border p-2.5 text-left transition hover:bg-[var(--surface-muted)]"
                style={{ borderColor: displayed?.run_id === item.run_id ? "color-mix(in srgb, var(--accent) 35%, transparent)" : "var(--border)" }}
                onClick={() => openHistoryRun(item.run_id)}
              >
                <div className="min-w-0">
                  <div className="text-[10px] font-semibold font-mono" style={{ color: "var(--ink-soft)" }}>{item.run_id}</div>
                  <div className="mt-0.5 text-[9px]" style={{ color: "var(--muted)" }}>
                    {formatDate(item.finished_at, { includeTime: true })} · {item.total_samples} sampel · recall {item.metrics?.recall_at_k ?? "—"}
                  </div>
                </div>
                <Icon name="chevronRight" size={14} style={{ color: "var(--muted)" }} />
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <SectionHeading title="Bandingkan run" description="Delta metrik antara dua eksekusi; gunakan sebelum mengubah pipeline." icon="layers" />
          <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <select className="select" value={leftId} onChange={(event) => setLeftId(event.target.value)} aria-label="Run kiri">
              <option value="">Run kiri...</option>
              {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.run_id}</option>)}
            </select>
            <select className="select" value={rightId} onChange={(event) => setRightId(event.target.value)} aria-label="Run kanan">
              <option value="">Run kanan...</option>
              {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.run_id}</option>)}
            </select>
            <button type="button" className="btn btn-secondary" onClick={compare}>
              <Icon name="layers" size={14} /> Bandingkan
            </button>
          </div>
          <div className="mt-2">
            <label className="label" htmlFor="baseline">Baseline regresi (opsional)</label>
            <select id="baseline" className="select" value={baselineId} onChange={(event) => setBaselineId(event.target.value)}>
              <option value="">Otomatis: run terbaru</option>
              {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.run_id}</option>)}
            </select>
          </div>
          {comparisonError && <div className="mt-2"><ErrorState error={comparisonError} compact /></div>}
          {comparison && (
            <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
              {Object.entries(comparison.metric_deltas || {}).slice(0, 10).map(([metric, delta]) => (
                <div key={metric} className="flex items-center justify-between border-b py-1 text-[10px] last:border-0" style={{ borderColor: "var(--border)" }}>
                  <span style={{ color: "var(--ink-soft)" }}>{titleCase(metric)}</span>
                  <span className="font-mono" style={{ color: delta < 0 ? "var(--danger)" : delta > 0 ? "var(--success)" : "var(--muted)" }}>
                    {delta > 0 ? "+" : ""}{(delta * 100).toFixed(2)} pp
                  </span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex items-start gap-2">
              <Icon name="shield" size={14} style={{ color: "var(--accent)" }} className="mt-0.5 shrink-0" />
              <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                Perubahan pipeline yang menurunkan metrik kritis di luar ambang harus memblokir rilis. Benchmark menyimpan git commit, corpus, dan konfigurasi untuk reproduksi.
              </p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}