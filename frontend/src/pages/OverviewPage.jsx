import { Badge, Card, EmptyState, ErrorState, PageHeader, SectionHeading, SkeletonCard, StatCard, StatusDot } from "../components/ui/Primitives";
import Icon from "../components/ui/Icon";
import { useAsyncData } from "../hooks/useAsyncData";
import { getPlatformOverview } from "../lib/api";
import { formatNumber, relativeTime, sourceKindLabel, titleCase, toneForStatus } from "../lib/format";

const QUICK_ACTIONS = [
  { id: "research", title: "Mulai riset hukum", description: "Ajukan pertanyaan dengan bukti, audit temporal, dan sitasi terverifikasi.", icon: "research" },
  { id: "documents", title: "Telusuri peraturan", description: "Navigasi hierarki instrumen, bab, pasal, ayat, dan perubahan.", icon: "documents" },
  { id: "compliance", title: "Analisis kepatuhan", description: "Periksa skenario atau klausul kontrak terhadap hukum Indonesia.", icon: "shield" },
  { id: "benchmark", title: "Jalankan evaluasi", description: "Ukur retrieval dan kualitas jawaban pada ILR-Bench.", icon: "benchmark" },
];

export default function OverviewPage({ navigate }) {
  const { data, error, isLoading, reload } = useAsyncData(() => getPlatformOverview());

  if (isLoading && !data) {
    return (
      <div>
        <PageHeader eyebrow="Workspace" title="Ringkasan Platform" description="Memuat statistik aktual dari backend..." />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => <SkeletonCard key={index} height={92} />)}
        </div>
        <div className="mt-5 grid gap-5 lg:grid-cols-3">
          <div className="lg:col-span-2"><SkeletonCard height={300} /></div>
          <SkeletonCard height={300} />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div>
        <PageHeader eyebrow="Workspace" title="Ringkasan Platform" />
        <ErrorState error={error} onRetry={reload} />
      </div>
    );
  }

  const statistics = data?.statistics || {};
  const health = data?.system_health || {};
  const components = Object.entries(health.components || {});
  const recent = data?.recent_activity || {};
  const sessions = recent.research_sessions || [];
  const regulations = recent.recent_regulations || [];
  const benchmarks = recent.benchmark_runs || [];
  const provenance = data?.data_provenance || {};

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Workspace"
        title="Ringkasan Platform"
        description="Statistik langsung dari corpus, graf pengetahuan, pipeline retrieval, dan penyimpanan riset."
        actions={
          <>
            <button type="button" className="btn btn-secondary btn-xs" onClick={reload}>
              <Icon name="refresh" size={14} />
              Segarkan
            </button>
            <button type="button" className="btn btn-primary btn-xs" onClick={() => navigate("research")}>
              <Icon name="research" size={14} />
              Riset baru
            </button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Peraturan terindeks" value={formatNumber(statistics.indexed_regulations)} hint={`${formatNumber(statistics.total_provisions)} ketentuan`} icon="documents" />
        <StatCard label="Pasal terindeks" value={formatNumber(statistics.indexed_articles)} hint="Termasuk ayat dan sub-bagian" icon="layers" tone="info" />
        <StatCard label="Sumber data aktif" value={formatNumber(statistics.active_legal_sources)} hint={`${formatNumber(statistics.configured_data_sources)} sumber terkonfigurasi`} icon="database" tone="success" />
        <StatCard label="Node graf" value={formatNumber(statistics.graph_nodes)} hint={`${formatNumber(statistics.graph_relationships)} relasi`} icon="graph" />
        <StatCard label="Relasi terverifikasi" value={formatNumber(statistics.graph_verified_edges)} hint="Edge dengan provenans" icon="shield" tone="success" />
        <StatCard label="Dokumen vektor" value={formatNumber(statistics.vector_documents)} hint="Koleksi ChromaDB" icon="cpu" tone="info" />
        <StatCard label="Ingesti terakhir" value={statistics.last_successful_ingestion ? relativeTime(statistics.last_successful_ingestion) : "Belum ada"} hint={statistics.last_successful_ingestion ? "Sinkronisasi berhasil" : "Unggah melalui Sumber Data"} icon="clock" />
        <StatCard label="Kesehatan retrieval" value={titleCase(statistics.retrieval_pipeline_health || "unknown")} hint="Liveness dan readiness terpisah" icon="activity" tone={toneForStatus(statistics.retrieval_pipeline_health)} />
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <SectionHeading
            title="Aktivitas riset terbaru"
            description="Sesi tersimpan dapat dibuka kembali dengan tanggal penelitian, corpus, dan konfigurasi model yang sama."
            icon="history"
            action={
              <button type="button" className="btn btn-ghost btn-xs" onClick={() => navigate("history")}>
                Lihat semua <Icon name="arrowRight" size={13} />
              </button>
            }
          />
          {sessions.length === 0 ? (
            <EmptyState
              icon="research"
              title="Belum ada sesi riset"
              description="Jalankan riset pertama. Setiap eksekusi otomatis disimpan ke riwayat dengan execution ID dan versi corpus."
              action={
                <button type="button" className="btn btn-primary btn-xs" onClick={() => navigate("research")}>
                  Mulai riset
                </button>
              }
            />
          ) : (
            <div className="divide-y" style={{ borderColor: "var(--border)" }}>
              {sessions.slice(0, 6).map((session) => (
                <button
                  type="button"
                  key={session.id}
                  onClick={() => navigate("research", { initialSession: session })}
                  className="flex w-full items-start gap-3 py-3 text-left transition hover:opacity-80"
                >
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>
                    <Icon name="research" size={15} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-semibold line-clamp-1" style={{ color: "var(--ink)" }}>
                      {session.title || session.query}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px]" style={{ color: "var(--muted)" }}>
                      <span>{relativeTime(session.created_at)}</span>
                      <span>·</span>
                      <span>{session.research_depth || "standard"}</span>
                      <span>·</span>
                      <span>{session.source_references?.length || 0} sumber</span>
                      {session.guardrails?.abstained && <Badge tone="warning">abstain</Badge>}
                    </div>
                  </div>
                  <Icon name="chevronRight" size={15} style={{ color: "var(--muted)" }} />
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeading title="Kesehatan sistem" description="Status dependency aktual, bukan nilai statis." icon="activity" />
          <div className="space-y-2.5">
            {components.map(([name, component]) => (
              <div key={name} className="flex items-start justify-between gap-3 rounded-lg px-2.5 py-2" style={{ background: "var(--surface-muted)" }}>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-[11px] font-semibold" style={{ color: "var(--ink)" }}>
                    <StatusDot status={component.status} />
                    {titleCase(name)}
                  </div>
                  <div className="mt-0.5 truncate text-[10px]" style={{ color: "var(--muted)" }} title={component.detail}>
                    {component.detail}
                  </div>
                </div>
                <Badge tone={toneForStatus(component.status)}>{component.status}</Badge>
              </div>
            ))}
          </div>
          <div className="mt-4 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
            <div className="flex items-center gap-2 text-[11px] font-semibold" style={{ color: "var(--ink)" }}>
              <Icon name="info" size={14} style={{ color: "var(--accent)" }} />
              Readiness
            </div>
            <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
              Probe liveness tidak membangun pipeline berat. Status siap berarti dependency kritis dapat dijangkau.
            </p>
          </div>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <SectionHeading
            title="Peraturan terbaru dalam korpus"
            description="Urutan berasal dari store hierarkis; tanda sumber membedakan data demonstrasi dan hasil ingesti."
            icon="documents"
          />
          {regulations.length === 0 ? (
            <EmptyState icon="documents" title="Korpus kosong" description="Impor dokumen melalui sumber data resmi." />
          ) : (
            <div className="space-y-1.5">
              {regulations.map((item) => (
                <button
                  type="button"
                  key={item.instrument_id}
                  onClick={() => navigate("documents", { instrumentId: item.instrument_id, nodeId: item.node_id })}
                  className="flex w-full items-start justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition hover:bg-[var(--surface-muted)]"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold line-clamp-1" style={{ color: "var(--ink)" }}>{item.title}</div>
                    <div className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                      {item.type} {item.number} / {item.year} · {item.article}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <Badge tone={item.data_origin === "verified" ? "success" : "neutral"}>{sourceKindLabel(item.data_origin)}</Badge>
                    <Badge tone={toneForStatus(item.status)}>{item.status}</Badge>
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeading title="Aksi cepat" description="Area kerja utama untuk riset, dokumen, kepatuhan, dan evaluasi." icon="sparkles" />
          <div className="grid gap-2 sm:grid-cols-2">
            {QUICK_ACTIONS.map((action) => (
              <button
                key={action.id}
                type="button"
                onClick={() => navigate(action.id)}
                className="group rounded-xl border p-3 text-left transition hover:shadow-sm"
                style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}
              >
                <div className="flex h-8 w-8 items-center justify-center rounded-lg" style={{ background: "var(--surface)", color: "var(--accent)" }}>
                  <Icon name={action.icon} size={16} />
                </div>
                <div className="mt-2 text-xs font-semibold" style={{ color: "var(--ink)" }}>{action.title}</div>
                <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{action.description}</p>
              </button>
            ))}
          </div>
          {benchmarks.length > 0 && (
            <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              <div className="label mb-2">Benchmark terakhir</div>
              {benchmarks.slice(0, 2).map((run) => (
                <button key={run.run_id} type="button" className="flex w-full items-center justify-between gap-2 py-1.5 text-left" onClick={() => navigate("benchmark")}>
                  <span className="truncate text-[11px]" style={{ color: "var(--ink-soft)" }}>{run.run_id} · {run.total_samples} sampel</span>
                  <span className="text-[10px]" style={{ color: "var(--muted)" }}>Recall {run.metrics?.recall_at_k ?? "—"}</span>
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div
        className="mt-5 flex flex-col gap-2 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between"
        style={{ borderColor: "color-mix(in srgb, var(--warning) 28%, transparent)", background: "var(--warning-soft)" }}
      >
        <div className="flex items-start gap-2.5">
          <Icon name="alert" size={17} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" />
          <div>
            <div className="text-xs font-semibold" style={{ color: "var(--warning)" }}>
              Provenans data harus dibaca sebelum mengutip
            </div>
            <p className="mt-0.5 text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
              {provenance.note} Data demonstrasi: {formatNumber(provenance.seed_provisions)} ketentuan; terverifikasi: {formatNumber(provenance.verified_provisions)}.
            </p>
          </div>
        </div>
        <button type="button" className="btn btn-secondary btn-xs shrink-0" onClick={() => navigate("sources")}>
          Lihat sumber
        </button>
      </div>

      {data?.generated_at && (
        <p className="mt-4 text-center text-[10px]" style={{ color: "var(--muted)" }}>
          Diperbarui {relativeTime(data.generated_at)} · Pipeline {health.status || "unknown"}
        </p>
      )}
    </div>
  );
}