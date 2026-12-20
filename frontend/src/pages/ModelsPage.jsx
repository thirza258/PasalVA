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
  const { tx } = useI18n();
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
      if (result.status === "ok") success(tx(`Koneksi ${role} berhasil.`, `${role} connection succeeded.`));
      else toastError(tx(`Koneksi ${role}: ${result.status}`, `${role} connection: ${result.status}`));
    } catch (err) {
      toastError(err.message || tx("Pengujian koneksi gagal.", "Connection test failed."));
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
        <PageHeader eyebrow="Model & Provider" title={tx("Konfigurasi Model", "Model Configuration")} description={tx("Memuat konfigurasi model...", "Loading model configuration...")} />
        <div className="grid gap-3 md:grid-cols-3">{Array.from({ length: 3 }).map((_, index) => <div key={index} className="skeleton h-40 rounded-2xl" />)}</div>
        <Card className="mt-4"><LoadingBlock lines={8} /></Card>
      </div>
    );
  }

  if (modelsQuery.error) {
    return (
      <div>
        <PageHeader eyebrow="Model & Provider" title={tx("Konfigurasi Model", "Model Configuration")} />
        <ErrorState error={modelsQuery.error} onRetry={modelsQuery.reload} />
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Model & Provider"
        title={tx("Konfigurasi Model", "Model Configuration")}
        description={tx(
          "Model planner, researcher, auditor, adjudicator, embedding, dan reranker dikonfigurasi terpusat. Fallback tidak pernah melewati validasi sitasi.",
          "Planner, researcher, auditor, adjudicator, embedding, and reranker models are centrally configured. Fallbacks never bypass citation validation.",
        )}
        actions={
          <button type="button" className="btn btn-secondary btn-xs" onClick={modelsQuery.reload}>
            <Icon name="refresh" size={13} /> {tx("Segarkan", "Refresh")}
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
                {provider.selected && <Badge tone="accent">{tx("aktif", "active")}</Badge>}
                <Badge tone={provider.configured ? "success" : "warning"}>{provider.configured ? tx("terkonfigurasi", "configured") : tx("belum", "unset")}</Badge>
              </div>
            </div>
            <h3 className="mt-2.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{provider.name}</h3>
            <div className="mt-1 text-[10px] font-mono break-all" style={{ color: "var(--muted)" }}>{provider.base_url}</div>
            <div className="mt-2 flex flex-wrap gap-1">
              <span className="chip text-[9px]">{provider.supports_fallback ? "fallback" : tx("tanpa fallback", "no fallback")}</span>
              {provider.credential_env && <span className="chip text-[9px]">{provider.credential_env}</span>}
            </div>
          </Card>
        ))}
      </div>

      <Card className="mt-4">
        <SectionHeading title={tx("Model per peran", "Models by role")} description={tx("Peran dapat memakai model berbeda; kredensial hanya berasal dari environment.", "Each role can use a different model; credentials come only from the environment.")} icon="cpu" />
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr><th>{tx("Peran", "Role")}</th><th>Model</th><th>Provider</th><th>Timeout</th><th>Retry</th><th>Status</th><th>{tx("Uji", "Test")}</th></tr>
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
                        auto · {(role.available_models || []).length} {tx("model gratis", "free models")}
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
                      {role.configured ? tx("siap", "ready") : tx("belum", "unset")}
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
            placeholder={tx("Kunci administrator untuk menguji koneksi (sessionStorage)", "Administrator key for connection tests (sessionStorage)")}
            value={key}
            onChange={(event) => setKey(event.target.value)}
            autoComplete="off"
          />
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => {
              setAdminKey(key.trim());
              success(
                key.trim()
                  ? tx("Kunci admin disimpan untuk sesi ini.", "Admin key saved for this session.")
                  : tx("Kunci admin dihapus.", "Admin key cleared."),
              );
            }}
          >
            <Icon name="save" size={13} /> {tx("Simpan kunci", "Save key")}
          </button>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionHeading title={tx("Estimasi biaya", "Cost estimate")} description={tx("Estimasi ilustratif, bukan harga kontrak. Model gratis dan lokal bernilai nol.", "Illustrative estimate, not contract pricing. Free and local models cost zero.")} icon="benchmark" />
          <div className="grid gap-2 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="cost-role">{tx("Peran", "Role")}</label>
              <select id="cost-role" className="select" value={costRole} onChange={(event) => setCostRole(event.target.value)}>
                {roles.filter((role) => !["embedding", "reranker"].includes(role.role)).map((role) => (
                  <option key={role.role} value={role.role}>{titleCase(role.role)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="cost-input">{tx("Input token", "Input tokens")}</label>
              <input id="cost-input" className="input" type="number" value={inputTokens} onChange={(event) => setInputTokens(event.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="cost-output">{tx("Output token", "Output tokens")}</label>
              <input id="cost-output" className="input" type="number" value={outputTokens} onChange={(event) => setOutputTokens(event.target.value)} />
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-xs mt-2" onClick={estimate} disabled={isEstimating || !key.trim()}>
            {isEstimating ? <Spinner size={12} /> : <Icon name="benchmark" size={12} />} {tx("Hitung estimasi", "Calculate estimate")}
          </button>
          {costError && <div className="mt-2"><ErrorState error={costError} compact /></div>}
          {cost && (
            <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
              <div className="text-xl font-bold" style={{ color: "var(--ink)" }}>${cost.estimated_usd}</div>
              <DataList columns={1} items={[["Model", cost.model], ["Input", `${cost.input_tokens} ${tx("token", "tokens")}`], ["Output", `${cost.output_tokens} ${tx("token", "tokens")}`], [tx("Catatan", "Note"), cost.note]]} />
            </div>
          )}
        </Card>

        <Card>
          <SectionHeading title={tx("Kebijakan fallback dan batas", "Fallback policy and boundaries")} icon="shield" />
          <ul className="space-y-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("Fallback hanya mengganti penyedia/model, bukan kebijakan hukum.", "Fallback only swaps provider/model, never legal policy.")}</li>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("Validasi sitasi deterministik tetap berjalan setelah fallback.", "Deterministic citation validation still runs after fallback.")}</li>
            <li className="flex items-start gap-2"><Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" /> {tx("Verifikasi temporal dan guardrails tidak dapat dilewati.", "Temporal verification and guardrails cannot be bypassed.")}</li>
            <li className="flex items-start gap-2"><Icon name="alert" size={12} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> {tx("Error autentikasi dan validasi tidak di-retry.", "Authentication and validation errors are not retried.")}</li>
            <li className="flex items-start gap-2"><Icon name="lock" size={12} style={{ color: "var(--info)" }} className="mt-0.5 shrink-0" /> {tx("Kredensial hanya dibaca dari environment atau secrets manager; UI tidak pernah menampilkannya.", "Credentials are read only from environment or secrets manager; the UI never displays them.")}</li>
          </ul>
          {snapshot.fallback_policy && (
            <div className="mt-3 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--ink-soft)" }}>
              {snapshot.fallback_policy}
            </div>
          )}
          {!roles.length && <EmptyState icon="cpu" title={tx("Tidak ada konfigurasi model", "No model configuration")} />}
        </Card>
      </div>
    </div>
  );
}
