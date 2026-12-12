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
  StatusDot,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import {
  estimateModelCost,
  getAdminKey,
  getModels,
  setAdminKey,
  testModelConnectivity,
} from "../lib/api";
import { titleCase } from "../lib/format";

export default function ModelsPage() {
  const { success, error: toastError } = useToast();
  const modelsQuery = useAsyncData(() => getModels());
  const [key, setKey] = useState(getAdminKey());
  const [tests, setTests] = useState({});
  const [testing, setTesting] = useState(null);
  const [costRole, setCostRole] = useState("adjudicator");
  const [inputTokens, setInputTokens] = useState("20000");
  const [outputTokens, setOutputTokens] = useState("4000");
  const [cost, setCost] = useState(null);
  const [costError, setCostError] = useState(null);
  const [isEstimating, setIsEstimating] = useState(false);

  const snapshot = modelsQuery.data || {};
  const roles = snapshot.roles || [];
  const providers = snapshot.providers || [];

  const testRole = async (role) => {
    setTesting(role);
    try {
      setAdminKey(key.trim());
      const result = await testModelConnectivity(role);
      setTests((current) => ({ ...current, [role]: result }));
      if (result.status === "ok") success(`Koneksi ${role} berhasil.`);
      else toastError(`Koneksi ${role}: ${result.status}`);
    } catch (err) {
      toastError(err.message || "Pengujian koneksi gagal.");
    } finally {
      setTesting(null);
    }
  };

  const estimate = async () => {
    setIsEstimating(true);
    setCostError(null);
    try {
      setAdminKey(key.trim());
      setCost(
        await estimateModelCost(
          costRole,
          Number(inputTokens) || 0,
          Number(outputTokens) || 0,
        ),
      );
    } catch (err) {
      setCostError(err);
    } finally {
      setIsEstimating(false);
    }
  };

  if (modelsQuery.isLoading) {
    return (
      <div>
        <PageHeader eyebrow="Model & Provider" title="Konfigurasi Model" description="Memuat konfigurasi model..." />
        <div className="grid gap-3 md:grid-cols-3">{Array.from({ length: 3 }).map((_, index) => <div key={index} className="skeleton h-40 rounded-2xl" />)}</div>
        <Card className="mt-4"><LoadingBlock lines={8} /></Card>
      </div>
    );
  }

  if (modelsQuery.error) {
    return (
      <div>
        <PageHeader eyebrow="Model & Provider" title="Konfigurasi Model" />
        <ErrorState error={modelsQuery.error} onRetry={modelsQuery.reload} />
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Model & Provider"
        title="Konfigurasi Model"
        description="Model planner, researcher, auditor, adjudicator, embedding, dan reranker dikonfigurasi terpusat. Fallback tidak pernah melewati validasi sitasi."
        actions={
          <button type="button" className="btn btn-secondary btn-xs" onClick={modelsQuery.reload}>
            <Icon name="refresh" size={13} /> Segarkan
          </button>
        }
      />

      <div className="grid gap-4 md:grid-cols-3">
        {providers.map((provider) => (
          <Card key={provider.id}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl" style={{ background: "var(--surface-muted)", color: "var(--accent)" }}>
                <Icon name={provider.id === "openrouter" ? "globe" : provider.id === "ollama" ? "cpu" : "layers"} size={17} />
              </div>
              <div className="flex items-center gap-1.5">
                {provider.selected && <Badge tone="accent">aktif</Badge>}
                <Badge tone={provider.configured ? "success" : "warning"}>{provider.configured ? "terkonfigurasi" : "belum"}</Badge>
              </div>
            </div>
            <h3 className="mt-2.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{provider.name}</h3>
            <div className="mt-1 text-[10px] font-mono break-all" style={{ color: "var(--muted)" }}>{provider.base_url}</div>
            <div className="mt-2 flex flex-wrap gap-1">
              <span className="chip text-[9px]">{provider.supports_fallback ? "fallback" : "tanpa fallback"}</span>
              {provider.credential_env && <span className="chip text-[9px]">{provider.credential_env}</span>}
            </div>
          </Card>
        ))}
      </div>

      <Card className="mt-4">
        <SectionHeading title="Model per peran" description="Peran dapat memakai model berbeda; kredensial hanya berasal dari environment." icon="cpu" />
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr><th>Peran</th><th>Model</th><th>Provider</th><th>Timeout</th><th>Retry</th><th>Status</th><th>Uji</th></tr>
            </thead>
            <tbody>
              {roles.map((role) => (
                <tr key={role.role}>
                  <td className="font-semibold" style={{ color: "var(--ink-soft)" }}>{titleCase(role.role)}</td>
                  <td className="font-mono text-[10px]">
                    {role.shuffle_models ? (
                      <span
                        className="inline-flex items-center gap-1.5"
                        title={(role.available_models || []).join("\n")}
                      >
                        auto · {(role.available_models || []).length} model gratis
                        <Badge tone="accent">shuffle</Badge>
                      </span>
                    ) : (
                      role.model
                    )}
                  </td>
                  <td>{role.provider}</td>
                  <td>{role.timeout_s}s</td>
                  <td>{role.max_retries}</td>
                  <td>
                    <span className="flex items-center gap-1.5">
                      <StatusDot status={role.configured ? "ok" : "warning"} />
                      {role.configured ? "siap" : "belum"}
                    </span>
                  </td>
                  <td>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={() => testRole(role.role)} disabled={testing === role.role || !key.trim()}>
                      {testing === role.role ? <Spinner size={11} /> : <Icon name="activity" size={11} />} Test
                    </button>
                    {tests[role.role] && (
                      <div className="mt-1 text-[9px]" style={{ color: tests[role.role].status === "ok" ? "var(--success)" : "var(--warning)" }}>
                        {tests[role.role].status} · {tests[role.role].latency_ms} ms
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            type="password"
            className="input flex-1"
            placeholder="Kunci administrator untuk menguji koneksi (sessionStorage)"
            value={key}
            onChange={(event) => setKey(event.target.value)}
            autoComplete="off"
          />
          <button type="button" className="btn btn-secondary btn-xs" onClick={() => { setAdminKey(key.trim()); success(key.trim() ? "Kunci admin disimpan untuk sesi ini." : "Kunci admin dihapus."); }}>
            <Icon name="save" size={13} /> Simpan kunci
          </button>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionHeading title="Estimasi biaya" description="Estimasi ilustratif, bukan harga kontrak. Model gratis dan lokal bernilai nol." icon="benchmark" />
          <div className="grid gap-2 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="cost-role">Peran</label>
              <select id="cost-role" className="select" value={costRole} onChange={(event) => setCostRole(event.target.value)}>
                {roles.filter((role) => !["embedding", "reranker"].includes(role.role)).map((role) => (
                  <option key={role.role} value={role.role}>{titleCase(role.role)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="cost-input">Input token</label>
              <input id="cost-input" className="input" type="number" value={inputTokens} onChange={(event) => setInputTokens(event.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="cost-output">Output token</label>
              <input id="cost-output" className="input" type="number" value={outputTokens} onChange={(event) => setOutputTokens(event.target.value)} />
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-xs mt-2" onClick={estimate} disabled={isEstimating || !key.trim()}>
            {isEstimating ? <Spinner size={12} /> : <Icon name="benchmark" size={12} />} Hitung estimasi
          </button>
          {costError && <div className="mt-2"><ErrorState error={costError} compact /></div>}
          {cost && (
            <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
              <div className="text-xl font-bold" style={{ color: "var(--ink)" }}>${cost.estimated_usd}</div>
              <DataList columns={1} items={[["Model", cost.model], ["Input", `${cost.input_tokens} token`], ["Output", `${cost.output_tokens} token`], ["Catatan", cost.note]]} />
            </div>
          )}
        </Card>

        <Card>
          <SectionHeading title="Kebijakan fallback dan batas" icon="shield" />
          <ul className="space-y-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> Fallback hanya mengganti penyedia/model, bukan kebijakan hukum.</li>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> Validasi sitasi deterministik tetap berjalan setelah fallback.</li>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> Verifikasi temporal dan guardrails tidak dapat dilewati.</li>
            <li className="flex items-start gap-2"><Icon name="alert" size={12} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> Error autentikasi dan validasi tidak di-retry.</li>
            <li className="flex items-start gap-2"><Icon name="lock" size={12} style={{ color: "var(--info)" }} className="mt-0.5 shrink-0" /> Kredensial hanya dibaca dari environment atau secrets manager; UI tidak pernah menampilkannya.</li>
          </ul>
          {snapshot.fallback_policy && (
            <div className="mt-3 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--ink-soft)" }}>
              {snapshot.fallback_policy}
            </div>
          )}
          {!roles.length && <EmptyState icon="cpu" title="Tidak ada konfigurasi model" />}
        </Card>
      </div>
    </div>
  );
}