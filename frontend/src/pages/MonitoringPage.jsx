import { useEffect, useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingBlock,
  PageHeader,
  SectionHeading,
  StatCard,
  StatusDot,
  Toggle,
} from "../components/ui/Primitives";
import { useAsyncData } from "../hooks/useAsyncData";
import { getMonitoring } from "../lib/api";
import { duration, formatNumber, relativeTime, titleCase, toneForStatus } from "../lib/format";

export default function MonitoringPage() {
  const { tx } = useI18n();
  const [autoRefresh, setAutoRefresh] = useState(true);
  const { data, error, isLoading, reload } = useAsyncData(() => getMonitoring(), []);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const timer = setInterval(reload, 5000);
    return () => clearInterval(timer);
  }, [autoRefresh, reload]);

  if (isLoading && !data) {
    return (
      <div>
        <PageHeader eyebrow="Observability" title={tx("Pemantauan Pipeline", "Pipeline Monitoring")} description={tx("Memuat metrik operasional...", "Loading operational metrics...")} />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <div key={index} className="skeleton h-24 rounded-2xl" />)}
        </div>
        <Card className="mt-4"><LoadingBlock lines={8} /></Card>
      </div>
    );
  }

  if (error) {
    return (
      <div>
        <PageHeader eyebrow="Observability" title={tx("Pemantauan Pipeline", "Pipeline Monitoring")} />
        <ErrorState error={error} onRetry={reload} />
      </div>
    );
  }

  const requests = data?.requests || {};
  const pipeline = data?.pipeline || {};
  const stageStats = pipeline.stage_stats || {};
  const recentExecutions = data?.recent_executions || [];
  const recentRequests = data?.recent_requests || [];
  const contracts = data?.stage_contracts || [];
  const modelRoles = data?.model_roles || [];

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Observability"
        title={tx("Pemantauan Pipeline", "Pipeline Monitoring")}
        description={tx(
          "Throughput, error rate, latency, stage metrics, dan eksekusi terbaru tanpa menyimpan prompt privat atau kunci API.",
          "Throughput, error rate, latency, stage metrics, and recent runs without storing private prompts or API keys.",
        )}
        actions={
          <>
            <Toggle checked={autoRefresh} onChange={setAutoRefresh} label={tx("Auto-refresh 5 detik", "Auto-refresh 5s")} />
            <button type="button" className="btn btn-secondary btn-xs" onClick={reload}>
              <Icon name="refresh" size={13} /> {tx("Segarkan", "Refresh")}
            </button>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border px-3 py-2 text-[10px]" style={{ borderColor: "var(--border)", background: "var(--surface-muted)", color: "var(--muted)" }}>
        <span className="font-semibold" style={{ color: "var(--ink-soft)" }}>LLM usage</span>
        <span>Prompt {formatNumber(data?.llm?.prompt_tokens || 0)} {tx("token", "tokens")}</span>
        <span>·</span>
        <span>Completion {formatNumber(data?.llm?.completion_tokens || 0)} {tx("token", "tokens")}</span>
        <span>·</span>
        <span>{tx("Estimasi biaya", "Estimated cost")} ${data?.llm?.estimated_cost_usd ?? 0}</span>
        <span className="ml-auto">{tx("Estimasi ilustratif, bukan penagihan.", "Illustrative estimate, not billing.")}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={tx("Total request", "Total requests")} value={formatNumber(requests.total)} hint={`${formatNumber(requests.errors)} ${tx("error", "errors")}`} icon="activity" />
        <StatCard label="Error rate" value={`${((requests.error_rate || 0) * 100).toFixed(2)}%`} hint="HTTP >= 400" icon="alert" tone={(requests.error_rate || 0) > 0.05 ? "danger" : "success"} />
        <StatCard label="Latency P50" value={`${requests.latency_p50_ms || 0} ms`} hint={`P95 ${requests.latency_p95_ms || 0} ms`} icon="clock" tone="info" />
        <StatCard label="Pipeline success" value={`${((pipeline.success_rate || 0) * 100).toFixed(1)}%`} hint={`${formatNumber(pipeline.completed)} ${tx("eksekusi selesai", "completed runs")}`} icon="shield" tone={(pipeline.success_rate || 0) >= 0.95 ? "success" : "warning"} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-4">
          <Card>
            <SectionHeading title={tx("Metrik per tahap", "Per-stage metrics")} description={tx("Durasi dan kegagalan dihitung dari setiap eksekusi pipeline.", "Duration and failures are computed from every pipeline run.")} icon="activity" />
            {Object.keys(stageStats).length === 0 ? (
              <EmptyState icon="activity" title={tx("Belum ada eksekusi", "No runs yet")} description={tx("Jalankan riset untuk mengisi metrik tahap.", "Run a research query to populate stage metrics.")} />
            ) : (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead><tr><th>{tx("Tahap", "Stage")}</th><th>{tx("Jumlah", "Count")}</th><th>P50</th><th>P95</th><th>{tx("Kegagalan", "Failures")}</th></tr></thead>
                  <tbody>
                    {Object.entries(stageStats).map(([stage, stats]) => (
                      <tr key={stage}>
                        <td style={{ color: "var(--ink-soft)" }}>{titleCase(stage)}</td>
                        <td>{stats.count}</td>
                        <td>{stats.p50_ms} ms</td>
                        <td>{stats.p95_ms} ms</td>
                        <td>
                          <Badge tone={stats.failures > 0 ? "warning" : "success"}>{stats.failures}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card>
            <SectionHeading title={tx("Eksekusi terbaru", "Recent executions")} description={tx("Status dan durasi per tahap; tidak ada rantai pemikiran privat.", "Status and duration per stage; no private chain-of-thought.")} icon="history" />
            {recentExecutions.length === 0 ? (
              <EmptyState icon="history" title={tx("Belum ada eksekusi pipeline", "No pipeline executions yet")} />
            ) : (
              <div className="space-y-2">
                {recentExecutions.slice(0, 8).map((execution) => (
                  <details key={execution.execution_id} className="rounded-xl border" style={{ borderColor: "var(--border)" }}>
                    <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 px-3 py-2.5">
                      <div className="flex items-center gap-2">
                        <StatusDot status={execution.status} />
                        <span className="text-[11px] font-semibold" style={{ color: "var(--ink)" }}>{execution.operation}</span>
                        <span className="text-[9px] font-mono" style={{ color: "var(--muted)" }}>{execution.execution_id}</span>
                      </div>
                      <div className="flex items-center gap-2 text-[9px]" style={{ color: "var(--muted)" }}>
                        <span>{duration(execution.duration_ms)}</span>
                        <Badge tone={toneForStatus(execution.status)}>{execution.status}</Badge>
                      </div>
                    </summary>
                    <div className="grid gap-1 border-t p-3 sm:grid-cols-2" style={{ borderColor: "var(--border)" }}>
                      {(execution.stages || []).map((stage) => (
                        <div key={`${execution.execution_id}-${stage.name}`} className="flex items-center justify-between gap-2 rounded-lg border px-2 py-1 text-[9px]" style={{ borderColor: "var(--border)" }}>
                          <span className="truncate" style={{ color: "var(--ink-soft)" }}>{titleCase(stage.name)}</span>
                          <span className="flex items-center gap-1" style={{ color: "var(--muted)" }}>
                            {stage.duration_ms} ms <StatusDot status={stage.status} />
                          </span>
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <SectionHeading title={tx("Request terbaru", "Recent requests")} description={tx("Request ID berguna untuk korelasi dengan log server.", "Request IDs are useful for correlating with server logs.")} icon="globe" />
            <div className="overflow-x-auto">
              <table className="table">
                <thead><tr><th>Request ID</th><th>{tx("Metode", "Method")}</th><th>Path</th><th>Status</th><th>{tx("Durasi", "Duration")}</th><th>{tx("Waktu", "Time")}</th></tr></thead>
                <tbody>
                  {recentRequests.slice(0, 12).map((request) => (
                    <tr key={request.request_id}>
                      <td className="font-mono text-[9px]">{request.request_id}</td>
                      <td>{request.method}</td>
                      <td className="max-w-[180px] truncate">{request.path}</td>
                      <td><Badge tone={request.status_code >= 500 ? "danger" : request.status_code >= 400 ? "warning" : "success"}>{request.status_code}</Badge></td>
                      <td>{request.duration_ms} ms</td>
                      <td>{relativeTime(new Date(request.timestamp * 1000).toISOString())}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>

        <aside className="space-y-4">
          <Card>
            <SectionHeading title={tx("Kontrak tahap", "Stage contracts")} description={tx("Timeout, retry, dan sifat kritis tiap tahap.", "Timeout, retries, and criticality of each stage.")} icon="layers" />
            <div className="space-y-1.5">
              {contracts.map((contract, index) => (
                <div key={contract.stage} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-semibold" style={{ color: "var(--ink-soft)" }}>{index + 1}. {contract.label}</span>
                    <Badge tone={contract.critical ? "danger" : "neutral"}>{contract.critical ? tx("kritis", "critical") : "degradable"}</Badge>
                  </div>
                  <div className="mt-1 flex gap-2 text-[9px]" style={{ color: "var(--muted)" }}>
                    <span>timeout {contract.timeout_s}s</span>
                    <span>·</span>
                    <span>retry {contract.max_attempts}</span>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <SectionHeading title={tx("Model per peran", "Models by role")} icon="cpu" />
            <div className="space-y-1.5">
              {modelRoles.map((role) => (
                <div key={role.role} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-semibold" style={{ color: "var(--ink-soft)" }}>{titleCase(role.role)}</span>
                    <StatusDot status={role.configured ? "ok" : "warning"} />
                  </div>
                  <div className="mt-0.5 truncate text-[9px] font-mono" style={{ color: "var(--muted)" }} title={role.model}>{role.model}</div>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <SectionHeading title={tx("Privasi log", "Log privacy")} icon="lock" />
            <ul className="space-y-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("Prompt lengkap tidak disimpan.", "Full prompts are never stored.")}</li>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("API key dan token tidak pernah dicatat.", "API keys and tokens are never logged.")}</li>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("Metrik hanya menyimpan metadata eksekusi.", "Metrics store execution metadata only.")}</li>
              <li className="flex items-start gap-1.5"><Icon name="alert" size={11} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> {tx(`Buffer metrik dibatasi ${formatNumber(500)} entri per proses.`, `Metric buffer is capped at ${formatNumber(500)} entries per process.`)}</li>
            </ul>
            <div className="mt-3 rounded-lg border p-2 text-[9px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
              {tx(
                "Multi-worker deployment memerlukan agregasi metrik eksternal; buffer ini per proses.",
                "Multi-worker deployments require external metric aggregation; this buffer is per process.",
              )}
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}
