import { useEffect, useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import Markdown from "../components/ui/Markdown";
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
  Tabs,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import {
  compareHistorySessions,
  createHistoryProject,
  deleteHistorySession,
  exportHistorySession,
  getHistorySession,
  listHistory,
  updateHistorySession,
} from "../lib/api";
import { downloadText, formatDate, relativeTime, titleCase } from "../lib/format";

export default function HistoryPage({ navigate }) {
  const { tx } = useI18n();
  const { success, error: toastError } = useToast();
  const [search, setSearch] = useState("");
  const [projectFilter, setProjectFilter] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [session, setSession] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [notes, setNotes] = useState("");
  const [title, setTitle] = useState("");
  const [projectId, setProjectId] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [mode, setMode] = useState("browse");
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [comparison, setComparison] = useState(null);
  const [comparisonError, setComparisonError] = useState(null);
  const [newProject, setNewProject] = useState("");
  const [creatingProject, setCreatingProject] = useState(false);

  const historyQuery = useAsyncData(
    ({ signal }) => listHistory({ q: search || undefined, projectId: projectFilter || undefined, signal }),
    [search, projectFilter],
  );
  const sessions = historyQuery.data?.sessions || [];
  const projects = historyQuery.data?.projects || [];

  useEffect(() => {
    if (!selectedId) {
      setSession(null);
      return undefined;
    }
    const controller = new AbortController();
    setDetailLoading(true);
    getHistorySession(selectedId, { signal: controller.signal })
      .then((data) => {
        setSession(data);
        setNotes(data.notes || "");
        setTitle(data.title || "");
        setProjectId(data.project_id || "");
      })
      .catch((err) => {
        if (err.name !== "AbortError") toastError(err.message);
      })
      .finally(() => setDetailLoading(false));
    return () => controller.abort();
  }, [selectedId, toastError]);

  const saveNotes = async () => {
    if (!selectedId) return;
    setIsSaving(true);
    try {
      const updated = await updateHistorySession(selectedId, {
        title,
        notes,
        projectId: projectId || null,
      });
      success(tx("Sesi riset diperbarui.", "Research session updated."));
      setSession((current) => ({ ...current, ...updated }));
      historyQuery.reload();
    } catch (err) {
      toastError(err.message || tx("Gagal menyimpan catatan.", "Failed to save notes."));
    } finally {
      setIsSaving(false);
    }
  };

  const removeSession = async () => {
    if (!selectedId) return;
    if (!window.confirm(tx("Hapus sesi riset ini dari riwayat? Tindakan ini tidak dapat dibatalkan.", "Delete this research session from history? This action cannot be undone."))) return;
    try {
      await deleteHistorySession(selectedId);
      success(tx("Sesi riset dihapus.", "Research session deleted."));
      setSelectedId(null);
      setSession(null);
      historyQuery.reload();
    } catch (err) {
      toastError(err.message || tx("Gagal menghapus sesi.", "Failed to delete session."));
    }
  };

  const exportSession = async () => {
    if (!selectedId) return;
    try {
      const markdown = await exportHistorySession(selectedId);
      downloadText(`${selectedId}.md`, markdown);
      success(tx("Ekspor Markdown dimulai.", "Markdown export started."));
    } catch (err) {
      toastError(err.message || tx("Ekspor gagal.", "Export failed."));
    }
  };

  const runComparison = async () => {
    if (!leftId || !rightId || leftId === rightId) {
      setComparisonError(new Error(tx("Pilih dua sesi yang berbeda.", "Select two different sessions.")));
      return;
    }
    setComparisonError(null);
    try {
      setComparison(await compareHistorySessions(leftId, rightId));
    } catch (err) {
      setComparisonError(err);
    }
  };

  const addProject = async () => {
    if (!newProject.trim()) return;
    setCreatingProject(true);
    try {
      await createHistoryProject(newProject.trim());
      setNewProject("");
      success(tx("Proyek riset dibuat.", "Research project created."));
      historyQuery.reload();
    } catch (err) {
      toastError(err.message || tx("Gagal membuat proyek.", "Failed to create project."));
    } finally {
      setCreatingProject(false);
    }
  };

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Research Archive"
        title={tx("Riwayat Riset", "Research History")}
        description={tx(
          "Sesi tersimpan mencakup pertanyaan, tanggal penelitian, corpus, konfigurasi model, sumber, dan snapshot hasil.",
          "Saved sessions capture the query, research date, corpus, model configuration, sources, and output snapshot.",
        )}
        actions={
          <Tabs
            active={mode}
            onChange={(next) => setMode(next)}
            tabs={[
              { id: "browse", label: tx("Sesi", "Sessions") },
              { id: "compare", label: tx("Bandingkan", "Compare") },
            ]}
          />
        }
      />

      {mode === "browse" ? (
        <div className="grid gap-4 xl:grid-cols-[380px_minmax(0,1fr)]">
          <Card padded={false} className="overflow-hidden">
            <div className="space-y-2 border-b p-3" style={{ borderColor: "var(--border)" }}>
              <div className="relative">
                <Icon name="search" size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
                <input className="input pl-9" placeholder={tx("Cari pertanyaan, judul, atau catatan...", "Search query, title, or notes...")} value={search} onChange={(event) => setSearch(event.target.value)} aria-label={tx("Cari riwayat", "Search history")} />
              </div>
              <select className="select" value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)} aria-label={tx("Filter proyek", "Filter project")}>
                <option value="">{tx("Semua proyek", "All projects")}</option>
                {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
              </select>
              <div className="flex gap-1.5">
                <input className="input flex-1" placeholder={tx("Proyek baru...", "New project...")} value={newProject} onChange={(event) => setNewProject(event.target.value)} aria-label={tx("Nama proyek baru", "New project name")} />
                <button type="button" className="btn btn-secondary btn-xs" onClick={addProject} disabled={creatingProject || !newProject.trim()}>
                  {creatingProject ? <Spinner size={12} /> : <Icon name="plus" size={12} />} {tx("Proyek", "Project")}
                </button>
              </div>
            </div>
            <div className="max-h-[calc(100dvh-260px)] overflow-y-auto scroll-thin p-2">
              {historyQuery.isLoading && <LoadingBlock lines={7} className="p-3" />}
              {historyQuery.error && <ErrorState error={historyQuery.error} onRetry={historyQuery.reload} compact />}
              {!historyQuery.isLoading && sessions.length === 0 && (
                <EmptyState icon="history" title={tx("Belum ada riwayat", "No history yet")} description={tx("Setiap riset yang dijalankan otomatis tersimpan di sini.", "Every completed research run is automatically saved here.")} action={<button type="button" className="btn btn-primary btn-xs" onClick={() => navigate("research")}>{tx("Mulai riset", "Start research")}</button>} />
              )}
              {sessions.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => { setSelectedId(item.id); setMode("browse"); }}
                  className="mb-1 w-full rounded-xl border p-3 text-left transition"
                  style={{
                    borderColor: selectedId === item.id ? "color-mix(in srgb, var(--accent) 35%, transparent)" : "transparent",
                    background: selectedId === item.id ? "var(--accent-soft)" : "transparent",
                  }}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-[11px] font-semibold line-clamp-2" style={{ color: "var(--ink)" }}>{item.title || item.query}</div>
                    {item.guardrails?.abstained && <Badge tone="warning">abstain</Badge>}
                  </div>
                  <p className="mt-1 line-clamp-1 text-[10px]" style={{ color: "var(--muted)" }}>{item.query}</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[9px]" style={{ color: "var(--muted)" }}>
                    <span>{relativeTime(item.created_at)}</span>
                    <span>·</span>
                    <span>{item.research_depth || "standard"}</span>
                    <span>·</span>
                    <span>{item.source_references?.length || 0} {tx("sumber", "sources")}</span>
                    {item.project_id && <span className="chip text-[8px]">{projects.find((project) => project.id === item.project_id)?.name || tx("proyek", "project")}</span>}
                  </div>
                </button>
              ))}
            </div>
          </Card>

          <div className="min-w-0">
            {!selectedId && (
              <Card><EmptyState icon="history" title={tx("Pilih sesi riset", "Select a research session")} description={tx("Detail sesi memuat jawaban, bukti, catatan, project, perbandingan, dan ekspor.", "Session details include the answer, evidence, notes, project, comparison, and export.")} /></Card>
            )}
            {selectedId && detailLoading && <Card><LoadingBlock lines={9} /></Card>}
            {selectedId && session && !detailLoading && (
              <div className="space-y-4 animate-fade-up">
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone="neutral">{session.research_depth || "standard"}</Badge>
                        {session.guardrails?.abstained && <Badge tone="warning">abstain</Badge>}
                        {session.verification?.evidence_status && <Badge tone={session.verification.evidence_status === "sufficient" ? "success" : "warning"}>{tx("bukti", "evidence")} {session.verification.evidence_status}</Badge>}
                      </div>
                      <h2 className="mt-2 text-sm font-bold leading-snug" style={{ color: "var(--ink)" }}>{session.title}</h2>
                      <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>{session.query}</p>
                    </div>
                    <div className="flex flex-wrap gap-1.5 no-print">
                      <button type="button" className="btn btn-primary btn-xs" onClick={() => navigate("research", { initialSession: session })}>
                        <Icon name="research" size={13} /> {tx("Buka di riset", "Open in research")}
                      </button>
                      <button type="button" className="btn btn-secondary btn-xs" onClick={exportSession}>
                        <Icon name="download" size={13} /> {tx("Ekspor", "Export")}
                      </button>
                      <button type="button" className="btn btn-danger btn-xs" onClick={removeSession} aria-label={tx("Hapus sesi", "Delete session")}>
                        <Icon name="trash" size={13} />
                      </button>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    <span>{tx("Dibuat", "Created")} {formatDate(session.created_at, { includeTime: true })}</span>
                    <span>·</span>
                    <span>{tx("Penelitian", "Research date")} {formatDate(session.research_date)}</span>
                    <span>·</span>
                    <span className="font-mono">{session.corpus_version || "corpus —"}</span>
                    <span>·</span>
                    <span className="font-mono">{session.execution_id}</span>
                  </div>
                </Card>

                <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
                  <Card>
                    <SectionHeading title={tx("Jawaban tersimpan", "Saved answer")} description={tx("Snapshot ini tidak dihitung ulang dan tidak berubah saat model atau corpus diperbarui.", "This snapshot is not recomputed and remains unchanged when models or corpus update.")} icon="fileText" />
                    <Markdown content={session.answer || ""} onCitation={(citation) => navigate("documents", { query: citation })} />
                    <div className="mt-4 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                      {session.snapshot?.disclaimer || session.guardrails?.disclaimer || tx("Alat riset hukum; bukan pengganti nasihat hukum profesional.", "Legal research tool; not a substitute for professional legal advice.")}
                    </div>
                  </Card>

                  <div className="space-y-3">
                    <Card>
                      <SectionHeading title="Metadata" icon="info" />
                      <DataList
                        columns={1}
                        items={[
                          ["Execution ID", session.execution_id],
                          [tx("Tanggal penelitian", "Research date"), formatDate(session.research_date)],
                          [tx("Kedalaman", "Depth"), session.research_depth],
                          ["Corpus", session.corpus_version],
                          ["Model", session.configuration?.llm_model],
                          ["Provider", session.configuration?.llm_provider],
                          ["Fusion", session.configuration?.fusion_mode],
                          [tx("Durasi", "Duration"), session.snapshot?.elapsed_ms ? `${session.snapshot.elapsed_ms} ms` : "—"],
                        ]}
                      />
                    </Card>
                    <Card>
                      <SectionHeading title={tx("Sumber", "Sources")} description={`${session.source_references?.length || 0} ${tx("ketentuan", "provisions")}`} icon="documents" />
                      <div className="max-h-52 space-y-1 overflow-y-auto scroll-thin">
                        {(session.source_references || []).map((source) => (
                          <button key={source.doc_id} type="button" className="w-full rounded-lg border p-2 text-left text-[10px] hover:bg-[var(--surface-muted)]" style={{ borderColor: "var(--border)" }} onClick={() => navigate("documents", { nodeId: source.doc_id, query: source.citation })}>
                            <div className="line-clamp-1 font-semibold" style={{ color: "var(--ink-soft)" }}>{source.citation}</div>
                            <div className="mt-0.5" style={{ color: "var(--muted)" }}>{source.status}</div>
                          </button>
                        ))}
                      </div>
                    </Card>
                  </div>
                </div>

                <Card>
                  <SectionHeading title={tx("Catatan dan proyek", "Notes and project")} description={tx("Catatan riset disimpan bersama sesi dan dapat dicari.", "Research notes are saved with the session and are searchable.")} icon="edit" />
                  <div className="grid gap-2 sm:grid-cols-[1fr_180px]">
                    <div>
                      <label className="label" htmlFor="history-title">{tx("Judul", "Title")}</label>
                      <input id="history-title" className="input" value={title} onChange={(event) => setTitle(event.target.value)} />
                    </div>
                    <div>
                      <label className="label" htmlFor="history-project">{tx("Proyek", "Project")}</label>
                      <select id="history-project" className="select" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
                        <option value="">{tx("Tanpa proyek", "No project")}</option>
                        {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
                      </select>
                    </div>
                  </div>
                  <div className="mt-2">
                    <label className="label" htmlFor="history-notes">{tx("Catatan", "Notes")}</label>
                    <textarea id="history-notes" className="textarea min-h-[110px] leading-relaxed" value={notes} onChange={(event) => setNotes(event.target.value)} placeholder={tx("Tambahkan catatan review, pertanyaan lanjutan, atau temuan...", "Add review notes, follow-up questions, or findings...")} />
                  </div>
                  <div className="mt-2 flex justify-end">
                    <button type="button" className="btn btn-primary btn-xs" onClick={saveNotes} disabled={isSaving}>
                      {isSaving ? <Spinner size={12} /> : <Icon name="save" size={13} />} {tx("Simpan perubahan", "Save changes")}
                    </button>
                  </div>
                </Card>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <Card>
            <SectionHeading title={tx("Bandingkan eksekusi riset", "Compare research runs")} description={tx("Bandingkan konfigurasi, corpus, status tahap, dan sumber yang dipakai.", "Compare configuration, corpus, stage status, and sources used.")} icon="layers" />
            <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
              <select className="select" value={leftId} onChange={(event) => setLeftId(event.target.value)} aria-label={tx("Sesi kiri", "Left session")}>
                <option value="">{tx("Sesi kiri...", "Left session...")}</option>
                {sessions.map((item) => <option key={item.id} value={item.id}>{item.title} · {relativeTime(item.created_at)}</option>)}
              </select>
              <select className="select" value={rightId} onChange={(event) => setRightId(event.target.value)} aria-label={tx("Sesi kanan", "Right session")}>
                <option value="">{tx("Sesi kanan...", "Right session...")}</option>
                {sessions.map((item) => <option key={item.id} value={item.id}>{item.title} · {relativeTime(item.created_at)}</option>)}
              </select>
              <button type="button" className="btn btn-primary" onClick={runComparison}>
                <Icon name="layers" size={14} /> {tx("Bandingkan", "Compare")}
              </button>
            </div>
            {comparisonError && <div className="mt-3"><ErrorState error={comparisonError} compact /></div>}
          </Card>

          {comparison && (
            <>
              <div className="grid gap-4 md:grid-cols-2">
                {[[tx("Sesi kiri", "Left session"), comparison.left], [tx("Sesi kanan", "Right session"), comparison.right]].map(([heading, item]) => (
                  <Card key={heading}>
                    <SectionHeading title={heading} description={item.title} icon="history" />
                    <DataList
                      columns={1}
                      items={[
                        ["Query", item.query],
                        [tx("Dibuat", "Created"), formatDate(item.created_at, { includeTime: true })],
                        [tx("Tanggal penelitian", "Research date"), formatDate(item.research_date)],
                        ["Corpus", item.corpus_version],
                        ["Model", item.configuration?.llm_model],
                        [tx("Kedalaman", "Depth"), item.research_depth],
                        [tx("Panjang jawaban", "Answer chars"), (item.answer || "").length],
                      ]}
                    />
                  </Card>
                ))}
              </div>
              <Card>
                <SectionHeading title={tx("Perbedaan", "Differences")} icon="layers" />
                <DataList
                  columns={1}
                  items={[
                    [tx("Query sama", "Same query"), comparison.comparison.same_query ? tx("Ya", "Yes") : tx("Tidak", "No")],
                    [tx("Corpus kiri", "Left corpus"), comparison.comparison.corpus_version?.left],
                    [tx("Corpus kanan", "Right corpus"), comparison.comparison.corpus_version?.right],
                    [tx("Sumber hanya kiri", "Left-only sources"), comparison.comparison.sources_only_left?.join(", ") || "—"],
                    [tx("Sumber hanya kanan", "Right-only sources"), comparison.comparison.sources_only_right?.join(", ") || "—"],
                    [tx("Sumber sama", "Shared sources"), comparison.comparison.shared_sources?.join(", ") || "—"],
                  ]}
                />
                <div className="mt-3 grid gap-3 md:grid-cols-2">
                  {[[tx("Status tahap kiri", "Left stage status"), comparison.comparison.stage_status?.left], [tx("Status tahap kanan", "Right stage status"), comparison.comparison.stage_status?.right]].map(([label, stages]) => (
                    <div key={label}>
                      <div className="label">{label}</div>
                      <div className="space-y-1">
                        {Object.entries(stages || {}).map(([stage, status]) => (
                          <div key={stage} className="flex items-center justify-between rounded-lg border px-2 py-1 text-[9px]" style={{ borderColor: "var(--border)" }}>
                            <span style={{ color: "var(--ink-soft)" }}>{titleCase(stage)}</span>
                            <Badge tone={status === "succeeded" ? "success" : status === "failed" ? "danger" : "neutral"}>{status}</Badge>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            </>
          )}
        </div>
      )}
    </div>
  );
}
