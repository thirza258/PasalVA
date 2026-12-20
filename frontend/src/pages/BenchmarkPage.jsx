import { useState } from "react";
import { useI18n } from "../i18n/i18nContext";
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
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import { compareBenchmarks, getBenchmarkHistory, getBenchmarkRun, runLegalBenchmark } from "../lib/api";
import { formatDate, titleCase } from "../lib/format";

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
  const { tx } = useI18n();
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

  const retrievalMetrics = [
    ["recall_at_k", "Recall@K"],
    ["precision_at_k", "Precision@K"],
    ["mrr", "MRR"],
    ["ndcg_at_k", "nDCG@K"],
    ["hit_rate_at_k", "Hit Rate@K"],
    ["instrument_recall", tx("Recall instrumen", "Instrument recall")],
  ];

  const answerMetrics = [
    ["faithfulness", "Faithfulness"],
    ["citation_precision", tx("Presisi sitasi", "Citation precision")],
    ["citation_recall", tx("Recall sitasi", "Citation recall")],
    ["answer_relevance", tx("Relevansi jawaban", "Answer relevance")],
    ["evidence_coverage", tx("Cakupan bukti", "Evidence coverage")],
    ["unsupported_claim_rate", tx("Klaim tak didukung", "Unsupported claim rate")],
    ["abstention_accuracy", tx("Akurasi abstain", "Abstention accuracy")],
    ["temporal_validity_accuracy", tx("Akurasi temporal", "Temporal accuracy")],
    ["conflict_detection_accuracy", tx("Deteksi konflik", "Conflict detection")],
  ];

  const execute = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await runLegalBenchmark(
        maxSamples === "all" ? null : Number(maxSamples),
        { baselineRunId: baselineId || undefined },
      );
      setRun(data);
      success(tx(`Benchmark selesai: ${data.total_samples} sampel.`, `Benchmark completed: ${data.total_samples} samples.`));
    } catch (err) {
      setError(err);
      toastError(err.message || tx("Benchmark gagal dijalankan.", "Benchmark failed to run."));
    } finally {
      setIsLoading(false);
    }
  };

  const compare = async () => {
    if (!leftId || !rightId || leftId === rightId) {
      setComparisonError(new Error(tx("Pilih dua run yang berbeda.", "Select two different runs.")));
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
        title={tx("Benchmark & Evaluasi", "Benchmark & Evaluation")}
        description={tx(
          "Evaluasi retrieval dan kualitas jawaban secara terpisah, dengan dataset, corpus, konfigurasi, commit, dan timestamp yang tercatat.",
          "Evaluate retrieval and answer quality separately, with recorded dataset, corpus, configuration, commit, and timestamp.",
        )}
        actions={
          <div className="flex items-center gap-2">
            <select className="select w-auto" value={maxSamples} onChange={(event) => setMaxSamples(event.target.value)} aria-label={tx("Jumlah sampel", "Sample count")}>
              <option value="1">1 {tx("sampel", "sample")}</option>
              <option value="3">3 {tx("sampel", "samples")}</option>
              <option value="5">5 {tx("sampel", "samples")}</option>
              <option value="8">8 {tx("sampel", "samples")}</option>
              <option value="all">{tx("Semua", "All")}</option>
            </select>
            <button type="button" className="btn btn-primary btn-xs" onClick={execute} disabled={isLoading}>
              {isLoading ? <Spinner size={14} /> : <Icon name="play" size={14} />}
              {isLoading ? tx("Menjalankan...", "Running...") : tx("Jalankan benchmark", "Run benchmark")}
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
              <div className="text-xs font-semibold" style={{ color: "var(--ink)" }}>{tx("Menjalankan ILR-Bench", "Running ILR-Bench")}</div>
              <p className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                {tx(
                  "Setiap sampel menjalankan pipeline lengkap. Proses dapat memakan waktu lebih lama pada mode non-mock.",
                  "Each sample runs the full pipeline. Execution may take longer in non-mock mode.",
                )}
              </p>
            </div>
          </div>
        </Card>
      )}

      {!displayed && !isLoading && (
        <Card className="mb-4">
          <EmptyState
            icon="benchmark"
            title={tx("Belum ada hasil benchmark", "No benchmark results yet")}
            description={tx(
              "Jalankan subset ILR-Bench untuk mengukur Recall@K, MRR, nDCG, presisi sitasi, abstention, temporal, dan conflict detection.",
              "Run an ILR-Bench subset to measure Recall@K, MRR, nDCG, citation precision, abstention, temporal validity, and conflict detection.",
            )}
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
                  <Badge tone="neutral">{displayed.total_samples} {tx("sampel", "samples")}</Badge>
                  <Badge tone={regression?.status === "regressed" ? "danger" : regression?.status === "passed" ? "success" : "neutral"}>
                    {tx("regresi", "regression")} {regression?.status || "n/a"}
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
                    <Icon name="chevronLeft" size={12} /> {tx("Kembali ke run saat ini", "Back to current run")}
                  </button>
                )}
                <button type="button" className="btn btn-secondary btn-xs" onClick={historyQuery.reload}>
                  <Icon name="refresh" size={12} /> {tx("Riwayat", "History")}
                </button>
              </div>
            </div>
            {regression?.regressions?.length > 0 && (
              <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "color-mix(in srgb, var(--danger) 30%, transparent)", background: "var(--danger-soft)" }}>
                <div className="flex items-center gap-2 text-[11px] font-bold" style={{ color: "var(--danger)" }}>
                  <Icon name="alert" size={14} /> {tx("Regresi kualitas terdeteksi", "Quality regression detected")}
                </div>
                <div className="mt-1.5 space-y-1">
                  {regression.regressions.map((item) => (
                    <div key={item.metric} className="text-[10px]" style={{ color: "var(--ink-soft)" }}>
                      {titleCase(item.metric)}: {item.baseline} → {item.current} (Δ {item.delta}, {tx("ambang", "threshold")} {item.threshold})
                    </div>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <SectionHeading title={tx("Evaluasi retrieval", "Retrieval evaluation")} description={tx("Dense, sparse, hybrid, dan graph dinilai dari bukti yang benar-benar dikembalikan.", "Dense, sparse, hybrid, and graph scored on actually returned evidence.")} icon="search" />
              <MetricGrid metrics={displayed.metrics} definitions={retrievalMetrics} />
              {displayed.retrieval_channels && Object.keys(displayed.retrieval_channels).length > 0 && (
                <div className="mt-3">
                  <div className="label">{tx("Evaluasi kanal independen", "Independent channel evaluation")}</div>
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
                  <div className="label">{tx("Per kanal retrieval", "By retrieval channel")}</div>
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
              <SectionHeading title={tx("Evaluasi jawaban", "Answer evaluation")} description={tx("Kualitas sitasi, grounding, abstention, dan penalaran temporal diukur terpisah.", "Citation quality, grounding, abstention, and temporal reasoning measured separately.")} icon="fileText" />
              <MetricGrid metrics={displayed.metrics} definitions={answerMetrics} />
              <div className="mt-3 text-[10px]" style={{ color: "var(--muted)" }}>
                {displayed.metrics?.samples_with_errors || 0} {tx("sampel mengalami error eksekusi.", "samples encountered execution errors.")}
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Card>
              <SectionHeading title={tx("Metrik per kategori", "Metrics by category")} icon="layers" />
              {displayed.category_metrics && Object.keys(displayed.category_metrics).length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="table">
                    <thead><tr><th>{tx("Kategori", "Category")}</th><th>Recall</th><th>MRR</th><th>Faith.</th><th>Abstain</th></tr></thead>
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
              ) : <EmptyState icon="benchmark" title={tx("Tidak ada metrik kategori", "No category metrics")} />}
            </Card>
            <Card>
              <SectionHeading title={tx("Reproduksibilitas", "Reproducibility")} description={tx("Semua informasi yang diperlukan untuk mengulang evaluasi.", "All details needed to reproduce this evaluation.")} icon="info" />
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
            <SectionHeading title={tx("Hasil per sampel", "Per-sample results")} description={tx("Rincian dapat diperiksa untuk menemukan regresi atau kegagalan abstain.", "Inspect individual rows to pinpoint regressions or abstention failures.")} icon="benchmark" />
            <div className="overflow-x-auto">
              <table className="table">
                <thead>
                  <tr>
                    <th>{tx("ID / kategori", "ID / category")}</th>
                    <th>Recall</th>
                    <th>MRR</th>
                    <th>nDCG</th>
                    <th>Faithfulness</th>
                    <th>{tx("Sitasi", "Citations")}</th>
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
                      <td>{sample.metrics?.faithfulness ? tx("ya", "yes") : tx("tidak", "no")}</td>
                      <td>{(sample.metrics?.citation_precision || 0).toFixed(2)}</td>
                      <td>{sample.abstained ? tx("ya", "yes") : tx("tidak", "no")}</td>
                      <td>
                        {sample.metrics?.temporal_validity_accuracy === null || sample.metrics?.temporal_validity_accuracy === undefined
                          ? "—"
                          : sample.metrics.temporal_validity_accuracy ? tx("lulus", "pass") : tx("gagal", "fail")}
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
          <SectionHeading title={tx("Riwayat run", "Run history")} description={tx("Pilih run untuk melihat detail atau membandingkan.", "Select a run to inspect or compare.")} icon="history" />
          {historyQuery.isLoading && <LoadingBlock lines={5} />}
          {historyQuery.error && <ErrorState error={historyQuery.error} onRetry={historyQuery.reload} compact />}
          {!historyQuery.isLoading && runs.length === 0 && <EmptyState icon="benchmark" title={tx("Belum ada run tersimpan", "No saved runs yet")} />}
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
                    {formatDate(item.finished_at, { includeTime: true })} · {item.total_samples} {tx("sampel", "samples")} · recall {item.metrics?.recall_at_k ?? "—"}
                  </div>
                </div>
                <Icon name="chevronRight" size={14} style={{ color: "var(--muted)" }} />
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <SectionHeading title={tx("Bandingkan run", "Compare runs")} description={tx("Delta metrik antara dua eksekusi; gunakan sebelum mengubah pipeline.", "Metric deltas between two runs; use before shipping pipeline changes.")} icon="layers" />
          <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <select className="select" value={leftId} onChange={(event) => setLeftId(event.target.value)} aria-label={tx("Run kiri", "Left run")}>
              <option value="">{tx("Run kiri...", "Left run...")}</option>
              {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.run_id}</option>)}
            </select>
            <select className="select" value={rightId} onChange={(event) => setRightId(event.target.value)} aria-label={tx("Run kanan", "Right run")}>
              <option value="">{tx("Run kanan...", "Right run...")}</option>
              {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.run_id}</option>)}
            </select>
            <button type="button" className="btn btn-secondary" onClick={compare}>
              <Icon name="layers" size={14} /> {tx("Bandingkan", "Compare")}
            </button>
          </div>
          <div className="mt-2">
            <label className="label" htmlFor="baseline">{tx("Baseline regresi (opsional)", "Regression baseline (optional)")}</label>
            <select id="baseline" className="select" value={baselineId} onChange={(event) => setBaselineId(event.target.value)}>
              <option value="">{tx("Otomatis: run terbaru", "Automatic: latest run")}</option>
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
                {tx(
                  "Perubahan pipeline yang menurunkan metrik kritis di luar ambang harus memblokir rilis. Benchmark menyimpan git commit, corpus, dan konfigurasi untuk reproduksi.",
                  "Pipeline changes that drop critical metrics beyond thresholds should block release. Benchmarks store git commit, corpus, and configuration for reproducibility.",
                )}
              </p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
