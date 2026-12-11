import { useEffect, useState } from "react";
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
        <PageHeader eyebrow="Observability" title="Pemantauan Pipeline" description="Memuat metrik operasional..." />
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
        <PageHeader eyebrow="Observability" title="Pemantauan Pipeline" />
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
        title="Pemantauan Pipeline"
        description="Throughput, error rate, latency, stage metrics, dan eksekusi terbaru tanpa menyimpan prompt privat atau kunci API."
        actions={
          <>
            <Toggle checked={autoRefresh} onChange={setAutoRefresh} label="Auto-refresh 5s" />
            <button type="button" className="btn btn-secondary btn-xs" onClick={reload}>
              <Icon name="refresh" size={13} /> Segarkan
            </button>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border px-3 py-2 text-[10px]" style={{ borderColor: "var(--border)", background: "var(--surface-muted)", color: "var(--muted)" }}>
        <span className="font-semibold" style={{ color: "var(--ink-soft)" }}>LLM usage</span>
        <span>Prompt {formatNumber(data?.llm?.prompt_tokens || 0)} token</span>
        <span>·</span>
        <span>Completion {formatNumber(data?.llm?.completion_tokens || 0)} token</span>
        <span>·</span>
        <span>Estimasi biaya ${data?.llm?.estimated_cost_usd ?? 0}</span>
        <span className="ml-auto">Estimasi ilustratif, bukan penagihan.</span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total request" value={formatNumber(requests.total)} hint={`${formatNumber(requests.errors)} error`} icon="activity" />
        <StatCard label="Error rate" value={`${((requests.error_rate || 0) * 100).toFixed(2)}%`} hint="HTTP >= 400" icon="alert" tone={(requests.error_rate || 0) > 0.05 ? "danger" : "success"} />
        <StatCard label="Latency P50" value={`${requests.latency_p50_ms || 0} ms`} hint={`P95 ${requests.latency_p95_ms || 0} ms`} icon="clock" tone="info" />
        <StatCard label="Pipeline success" value={`${((pipeline.success_rate || 0) * 100).toFixed(1)}%`} hint={`${formatNumber(pipeline.completed)} eksekusi selesai`} icon="shield" tone={(pipeline.success_rate || 0) >= 0.95 ? "success" : "warning"} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-4">
          <Card>
            <SectionHeading title="Metrik per tahap" description="Durasi dan kegagalan dihitung dari setiap eksekusi pipeline." icon="activity" />
            {Object.keys(stageStats).length === 0 ? (
              <EmptyState icon="activity" title="Belum ada eksekusi" description="Jalankan riset untuk mengisi metrik tahap." />
            ) : (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead><tr><th>Tahap</th><th>Jumlah</th><th>P50</th><th>P95</th><th>Kegagalan</th></tr></thead>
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
            <SectionHeading title="Eksekusi terbaru" description="Status dan durasi per tahap; tidak ada rantai pemikiran privat." icon="history" />
            {recentExecutions.length === 0 ? (
              <EmptyState icon="history" title="Belum ada eksekusi pipeline" />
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
            <SectionHeading title="Request terbaru" description="Request ID berguna untuk korelasi dengan log server." icon="globe" />
            <div className="overflow-x-auto">
              <table className="table">
                <thead><tr><th>Request ID</th><th>Metode</th><th>Path</th><th>Status</th><th>Durasi</th><th>Waktu</th></tr></thead>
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
            <SectionHeading title="Kontrak tahap" description="Timeout, retry, dan sifat kritis tiap tahap." icon="layers" />
            <div className="space-y-1.5">
              {contracts.map((contract, index) => (
                <div key={contract.stage} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-semibold" style={{ color: "var(--ink-soft)" }}>{index + 1}. {contract.label}</span>
                    <Badge tone={contract.critical ? "danger" : "neutral"}>{contract.critical ? "kritis" : "degradable"}</Badge>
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
            <SectionHeading title="Model per peran" icon="cpu" />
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
            <SectionHeading title="Privasi log" icon="lock" />
            <ul className="space-y-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> Prompt lengkap tidak disimpan.</li>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> API key dan token tidak pernah dicatat.</li>
              <li className="flex items-start gap-1.5"><Icon name="check" size={11} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> Metrik hanya menyimpan metadata eksekusi.</li>
              <li className="flex items-start gap-1.5"><Icon name="alert" size={11} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> Buffer metrik dibatasi {formatNumber(500)} entri per proses.</li>
            </ul>
            <div className="mt-3 rounded-lg border p-2 text-[9px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
              Multi-worker deployment memerlukan agregasi metrik eksternal; buffer ini per proses.
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}