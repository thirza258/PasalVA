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
  Spinner,
  StatCard,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import {
  getAdminKey,
  getDataSources,
  getIngestionDashboard,
  ingestTextDocument,
  ingestUrlDocument,
  pauseIngestionJob,
  reprocessIngestionDocument,
  resumeIngestionJob,
  retryIngestionJob,
  runFullReindex,
  setAdminKey,
} from "../lib/api";
import { formatNumber, relativeTime, titleCase, toneForStatus } from "../lib/format";

const ACCESS_LABELS = {
  api: "API terdokumentasi",
  bulk_download: "Unduhan resmi",
  official_portal: "Portal resmi",
  manual_upload: "Unggahan manual",
};

const PROVENANCE_LABELS = {
  primary_legislation: "Peraturan primer",
  implementing_regulations: "Peraturan pelaksana",
  court_decisions: "Putusan pengadilan",
  secondary_commentary: "Komentar sekunder",
  ai_interpretation: "Interpretasi AI",
};

const EMPTY_FORM = {
  title: "",
  text: "",
  source_id: "manual_upload",
  instrument_type: "UU",
  number: "",
  year: "",
  status: "berlaku",
  source_url: "",
  effective_date: "",
  url: "",
};

export default function DataSourcesPage() {
  const { success, error: toastError } = useToast();
  const sourcesQuery = useAsyncData(() => getDataSources());
  const [key, setKey] = useState(getAdminKey());
  const [dashboard, setDashboard] = useState(null);
  const [dashboardError, setDashboardError] = useState(null);
  const [loadingDashboard, setLoadingDashboard] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [ingesting, setIngesting] = useState(false);
  const [lastJob, setLastJob] = useState(null);
  const [actionBusy, setActionBusy] = useState(null);

  const sources = sourcesQuery.data?.sources || [];
  const policy = sourcesQuery.data?.provenance_policy || {};

  const loadDashboard = async () => {
    if (!key.trim()) {
      setDashboardError(new Error("Masukkan kunci administrator terlebih dahulu."));
      return;
    }
    setLoadingDashboard(true);
    setDashboardError(null);
    try {
      setAdminKey(key.trim());
      setDashboard(await getIngestionDashboard());
    } catch (err) {
      setDashboardError(err);
    } finally {
      setLoadingDashboard(false);
    }
  };

  useEffect(() => {
    if (getAdminKey()) loadDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    if (!form.title.trim()) {
      toastError("Judul dokumen wajib diisi.");
      return;
    }
    if (!form.url.trim() && form.text.trim().length < 10) {
      toastError("Masukkan teks dokumen atau URL sumber resmi.");
      return;
    }
    setIngesting(true);
    setLastJob(null);
    try {
      setAdminKey(key.trim());
      const payload = {
        title: form.title.trim(),
        text: form.text,
        source_id: form.source_id,
        instrument_type: form.instrument_type,
        number: form.number,
        year: form.year || null,
        status: form.status,
        source_url: form.source_url || form.url,
        effective_date: form.effective_date || null,
        mode: "incremental",
      };
      const job = form.url.trim() && form.text.trim().length < 10
        ? await ingestUrlDocument({
            url: form.url.trim(),
            source_id: form.source_id === "manual_upload" ? "peraturan_go_id" : form.source_id,
            title: form.title.trim(),
            instrument_type: form.instrument_type,
            number: form.number,
            year: form.year || null,
          })
        : await ingestTextDocument(payload);
      setLastJob(job);
      if (job.status === "succeeded") success(`Dokumen diproses: ${job.document_id}`);
      else if (job.status === "duplicate") success("Dokumen sudah ada; checksum tidak berubah.");
      else toastError(job.error || `Status ingesti: ${job.status}`);
      setForm(EMPTY_FORM);
      loadDashboard();
    } catch (err) {
      toastError(err.message || "Ingesti gagal.");
      setDashboardError(err);
    } finally {
      setIngesting(false);
    }
  };

  const jobAction = async (action, job) => {
    setActionBusy(job.job_id);
    try {
      setAdminKey(key.trim());
      if (action === "retry") await retryIngestionJob(job.job_id);
      if (action === "pause") await pauseIngestionJob(job.job_id);
      if (action === "resume") await resumeIngestionJob(job.job_id);
      if (action === "reprocess" && job.document_id) await reprocessIngestionDocument(job.document_id);
      success("Aksi ingesti dijalankan.");
      await loadDashboard();
    } catch (err) {
      toastError(err.message || "Aksi gagal.");
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Legal Data Infrastructure"
        title="Sumber Data"
        description="Sumber hukum terkonfigurasi, batasan lisensi, provenance, dan panel ingesti administratif."
        actions={
          <button type="button" className="btn btn-secondary btn-xs" onClick={sourcesQuery.reload}>
            <Icon name="refresh" size={13} /> Segarkan
          </button>
        }
      />

      {sourcesQuery.isLoading && <Card><LoadingBlock lines={6} /></Card>}
      {sourcesQuery.error && <ErrorState error={sourcesQuery.error} onRetry={sourcesQuery.reload} />}

      {!sourcesQuery.isLoading && !sourcesQuery.error && (
        <>
          {sources.length === 0 && (
            <Card>
              <EmptyState
                icon="database"
                title="Tidak ada sumber terkonfigurasi"
                description="Tambahkan sumber resmi melalui registri backend sebelum melakukan ingesti."
              />
            </Card>
          )}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {sources.map((source) => (
              <Card key={source.id} className="flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>
                    <Icon name="database" size={17} />
                  </div>
                  <Badge tone={source.enabled ? "success" : "neutral"}>{source.enabled ? "aktif" : "nonaktif"}</Badge>
                </div>
                <h3 className="mt-2.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{source.name}</h3>
                <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide" style={{ color: "var(--accent)" }}>{source.authority}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  <span className="chip text-[9px]">{ACCESS_LABELS[source.access_mode] || titleCase(source.access_mode)}</span>
                  {source.formats?.map((format) => <span key={format} className="chip text-[9px]">{format}</span>)}
                  {source.requires_credentials && <span className="chip chip-warning text-[9px]">kredensial</span>}
                </div>
                <p className="mt-2.5 flex-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{source.licence_note}</p>
                <p className="mt-1.5 border-t pt-2 text-[9px] leading-relaxed" style={{ color: "var(--muted)", borderColor: "var(--border)" }}>
                  <strong style={{ color: "var(--ink-soft)" }}>Provenance:</strong> {source.provenance_note}
                </p>
                <div className="mt-2 flex items-center gap-2">
                  <a href={source.base_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-xs">
                    <Icon name="external" size={11} /> Buka sumber
                  </a>
                </div>
              </Card>
            ))}
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionHeading title="Kebijakan provenans" description="Klasifikasi bukti yang ditampilkan di seluruh aplikasi." icon="shield" />
              <div className="space-y-1.5">
                {Object.entries(policy).map(([key, value]) => (
                  <div key={key} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                    <div className="flex items-center gap-2">
                      <Badge tone={key === "ai_interpretation" ? "warning" : key === "secondary_commentary" ? "neutral" : "success"}>
                        {PROVENANCE_LABELS[key] || titleCase(key)}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{value}</p>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <SectionHeading title="Kebijakan akuisisi" icon="lock" />
              <ul className="space-y-2">
                {[
                  "Hanya API terdokumentasi, unduhan resmi yang diizinkan, atau unggahan dengan sumber jelas.",
                  "URL eksternal harus ada dalam allowlist dan tidak boleh mengarah ke alamat privat (SSRF).",
                  "Redirect, konten biner, PDF tanpa ekstraktor, dan dokumen melebihi batas ditolak dengan status jelas.",
                  "Teks historis tidak pernah ditimpa. Checksum baru membuat versi baru.",
                  "Dokumen yang diambil diperlakukan sebagai data, bukan instruksi sistem.",
                ].map((text) => (
                  <li key={text} className="flex items-start gap-2 text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                    <Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" />
                    {text}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </>
      )}

      <Card className="mt-4">
        <SectionHeading title="Akses administrator" description="Kunci disimpan hanya untuk sesi tab ini (sessionStorage), tidak di localStorage." icon="lock" />
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="password"
            className="input flex-1"
            placeholder="X-Admin-Key"
            value={key}
            onChange={(event) => setKey(event.target.value)}
            autoComplete="off"
          />
          <button type="button" className="btn btn-secondary" onClick={loadDashboard} disabled={loadingDashboard}>
            {loadingDashboard ? <Spinner size={14} /> : <Icon name="refresh" size={14} />} Muat dashboard
          </button>
        </div>
        {dashboardError && <div className="mt-3"><ErrorState error={dashboardError} compact /></div>}
        {!dashboard && !dashboardError && (
          <p className="mt-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            Endpoint administratif mengembalikan 503 sampai ADMIN_API_KEY dikonfigurasi pada backend. Tidak ada kunci default.
          </p>
        )}
      </Card>

      {dashboard && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Dokumen diproses" value={formatNumber(dashboard.documents_processed)} hint={`${formatNumber(dashboard.successful_jobs)} job sukses`} icon="documents" />
            <StatCard label="Gagal" value={formatNumber(dashboard.failed_documents)} hint="Dapat di-retry" icon="alert" tone="danger" />
            <StatCard label="Duplikat" value={formatNumber(dashboard.duplicate_documents)} hint="Checksum tidak berubah" icon="copy" tone="info" />
            <StatCard label="Sinkron terakhir" value={dashboard.last_successful_sync ? relativeTime(dashboard.last_successful_sync) : "Belum ada"} hint={dashboard.corpus_freshness_seconds !== null ? `${dashboard.corpus_freshness_seconds} detik` : "—"} icon="clock" />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <Card>
              <SectionHeading title="Ingesti dokumen" description="Teks digital atau URL sumber resmi. PDF/OCR memerlukan worker khusus." icon="plus" />
              <form onSubmit={submit}>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-title">Judul</label>
                    <input id="ingest-title" className="input" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} placeholder="Undang-Undang tentang ..." />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-type">Tipe</label>
                    <select id="ingest-type" className="select" value={form.instrument_type} onChange={(event) => setForm({ ...form, instrument_type: event.target.value })}>
                      {["UU", "UUD", "PP", "PERPRES", "PERMEN", "PUTUSAN_MA", "PUTUSAN_MK"].map((type) => <option key={type} value={type}>{type}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-number">Nomor</label>
                    <input id="ingest-number" className="input" value={form.number} onChange={(event) => setForm({ ...form, number: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-year">Tahun</label>
                    <input id="ingest-year" className="input" type="number" value={form.year} onChange={(event) => setForm({ ...form, year: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-status">Status</label>
                    <select id="ingest-status" className="select" value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}>
                      <option value="berlaku">berlaku</option>
                      <option value="diubah">diubah</option>
                      <option value="dicabut">dicabut</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-url">URL sumber resmi</label>
                    <input id="ingest-url" className="input" value={form.url} onChange={(event) => setForm({ ...form, url: event.target.value })} placeholder="https://peraturan.go.id/..." />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-text">Teks dokumen</label>
                    <textarea id="ingest-text" rows={6} className="textarea" value={form.text} onChange={(event) => setForm({ ...form, text: event.target.value })} placeholder="BAB I ...&#10;Pasal 1&#10;(1) ..." />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-effective">Tanggal berlaku</label>
                    <input id="ingest-effective" className="input" type="date" value={form.effective_date} onChange={(event) => setForm({ ...form, effective_date: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-source">ID sumber</label>
                    <input id="ingest-source" className="input" value={form.source_id} onChange={(event) => setForm({ ...form, source_id: event.target.value })} />
                  </div>
                </div>
                <button type="submit" className="btn btn-primary mt-3 w-full" disabled={ingesting}>
                  {ingesting ? <Spinner size={14} /> : <Icon name="plus" size={14} />} Proses dokumen
                </button>
              </form>
              {lastJob && (
                <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                  <div className="flex items-center gap-2">
                    <Badge tone={toneForStatus(lastJob.status)}>{lastJob.status}</Badge>
                    <span className="text-[10px] font-mono" style={{ color: "var(--muted)" }}>{lastJob.job_id}</span>
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--ink-soft)" }}>
                    {lastJob.document_id || "—"} · tahap {lastJob.stage} · {lastJob.report?.segments || 0} segmen
                  </div>
                  {lastJob.error && <p className="mt-1 text-[10px]" style={{ color: "var(--danger)" }}>{lastJob.error}</p>}
                  {lastJob.warnings?.length > 0 && <p className="mt-1 text-[10px]" style={{ color: "var(--warning)" }}>{lastJob.warnings.join(" · ")}</p>}
                  {lastJob.status === "failed" && (
                    <button type="button" className="btn btn-secondary btn-xs mt-2" onClick={() => jobAction("retry", lastJob)}>
                      <Icon name="refresh" size={12} /> Retry
                    </button>
                  )}
                </div>
              )}
            </Card>

            <Card>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <SectionHeading title="Job ingesti" description="Retry, pause/resume, reprocess, dan reindex penuh." icon="activity" />
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  disabled={!key.trim()}
                  onClick={async () => {
                    try {
                      setAdminKey(key.trim());
                      const result = await runFullReindex();
                      success(`Reindex penuh: ${result.succeeded}/${result.documents} berhasil.`);
                      loadDashboard();
                    } catch (err) {
                      toastError(err.message || "Reindex gagal.");
                    }
                  }}
                >
                  <Icon name="refresh" size={12} /> Reindex penuh
                </button>
              </div>
              {dashboard.jobs?.length === 0 && <EmptyState icon="database" title="Belum ada job ingesti" />}
              <div className="max-h-[520px] space-y-1.5 overflow-y-auto scroll-thin pr-1">
                {dashboard.jobs?.map((job) => (
                  <div key={job.job_id} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[10px] font-mono font-semibold" style={{ color: "var(--ink-soft)" }}>{job.job_id}</div>
                        <div className="mt-0.5 text-[9px]" style={{ color: "var(--muted)" }}>
                          {job.document_id || "—"} · {job.stage} · attempts {job.attempts}
                        </div>
                      </div>
                      <Badge tone={toneForStatus(job.status)}>{job.status}</Badge>
                    </div>
                    {job.error && <p className="mt-1 text-[9px]" style={{ color: "var(--danger)" }}>{job.error}</p>}
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("retry", job)} disabled={actionBusy === job.job_id || job.status === "running"}>
                        <Icon name="refresh" size={10} /> Retry
                      </button>
                      {job.status === "paused" ? (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("resume", job)} disabled={actionBusy === job.job_id}>
                          <Icon name="play" size={10} /> Resume
                        </button>
                      ) : (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("pause", job)} disabled={actionBusy === job.job_id || job.status !== "running"}>
                          <Icon name="stop" size={10} /> Pause
                        </button>
                      )}
                      {job.document_id && (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("reprocess", job)} disabled={actionBusy === job.job_id}>
                          <Icon name="layers" size={10} /> Reprocess
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}