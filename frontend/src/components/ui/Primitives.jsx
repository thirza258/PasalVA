import React from "react";
import { useI18n } from "../../i18n/i18nContext";
import Icon from "./Icon";

export function PageHeader({ eyebrow, title, description, actions, children }) {
  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between mb-6">
      <div className="min-w-0">
        {eyebrow && (
          <div className="text-[11px] font-bold uppercase tracking-[0.16em] mb-2" style={{ color: "var(--accent)" }}>
            {eyebrow}
          </div>
        )}
        <h1 className="text-2xl sm:text-[28px] font-bold leading-tight" style={{ color: "var(--ink)" }}>
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 max-w-3xl text-sm leading-relaxed" style={{ color: "var(--muted)" }}>
            {description}
          </p>
        )}
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}

export function Card({ children, className = "", padded = true, ...props }) {
  return (
    <div className={`card ${padded ? "p-5" : ""} ${className}`} {...props}>
      {children}
    </div>
  );
}

export function SectionHeading({ title, description, action, icon }) {
  return (
    <div className="flex items-start justify-between gap-3 mb-4">
      <div>
        <h2 className="text-sm font-bold flex items-center gap-2" style={{ color: "var(--ink)" }}>
          {icon && <Icon name={icon} size={16} style={{ color: "var(--accent)" }} />}
          {title}
        </h2>
        {description && (
          <p className="text-xs mt-1 leading-relaxed" style={{ color: "var(--muted)" }}>
            {description}
          </p>
        )}
      </div>
      {action}
    </div>
  );
}

const TONES = {
  neutral: { background: "var(--surface-muted)", color: "var(--ink-soft)", borderColor: "var(--border)" },
  accent: { background: "var(--accent-soft)", color: "var(--accent-ink)", borderColor: "color-mix(in srgb, var(--accent) 25%, transparent)" },
  success: { background: "var(--success-soft)", color: "var(--success)", borderColor: "color-mix(in srgb, var(--success) 25%, transparent)" },
  warning: { background: "var(--warning-soft)", color: "var(--warning)", borderColor: "color-mix(in srgb, var(--warning) 25%, transparent)" },
  danger: { background: "var(--danger-soft)", color: "var(--danger)", borderColor: "color-mix(in srgb, var(--danger) 25%, transparent)" },
  info: { background: "var(--info-soft)", color: "var(--info)", borderColor: "color-mix(in srgb, var(--info) 25%, transparent)" },
};

export function Badge({ children, tone = "neutral", dot = false, className = "" }) {
  const style = TONES[tone] || TONES.neutral;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${className}`}
      style={style}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full" style={{ background: "currentColor" }} />}
      {children}
    </span>
  );
}

export function StatusDot({ status }) {
  const color =
    status === "ok" || status === "ready" || status === "succeeded" || status === "sufficient"
      ? "var(--success)"
      : status === "degraded" || status === "warning" || status === "outdated_warning" || status === "partial"
        ? "var(--warning)"
        : status === "failed" || status === "unreachable" || status === "insufficient" || status === "conflicting"
          ? "var(--danger)"
          : "var(--muted)";
  return <span className="h-2 w-2 rounded-full shrink-0" style={{ background: color }} />;
}

export function StatCard({ label, value, hint, icon, tone = "accent", onClick }) {
  const content = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="text-[11px] font-bold uppercase tracking-[0.1em]" style={{ color: "var(--muted)" }}>
          {label}
        </div>
        {icon && (
          <div
            className="h-8 w-8 rounded-lg flex items-center justify-center shrink-0"
            style={{ background: TONES[tone]?.background, color: TONES[tone]?.color }}
          >
            <Icon name={icon} size={16} />
          </div>
        )}
      </div>
      <div className="metric-value mt-2" style={{ color: "var(--ink)" }}>
        {value}
      </div>
      {hint && (
        <div className="text-[11px] mt-1.5 leading-relaxed" style={{ color: "var(--muted)" }}>
          {hint}
        </div>
      )}
    </>
  );
  if (onClick) {
    return (
      <button type="button" onClick={onClick} className="card p-4 text-left w-full transition hover:shadow-md">
        {content}
      </button>
    );
  }
  return <div className="card p-4">{content}</div>;
}

export function EmptyState({ title, description, icon = "layers", action }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-4">
      <div
        className="h-12 w-12 rounded-2xl flex items-center justify-center mb-3"
        style={{ background: "var(--surface-muted)", color: "var(--muted)" }}
      >
        <Icon name={icon} size={22} />
      </div>
      <div className="text-sm font-semibold" style={{ color: "var(--ink)" }}>
        {title}
      </div>
      {description && (
        <p className="text-xs mt-1.5 max-w-md leading-relaxed" style={{ color: "var(--muted)" }}>
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, compact = false }) {
  const { t } = useI18n();
  return (
    <div
      className={`rounded-xl border flex items-start gap-3 ${compact ? "p-3" : "p-5"}`}
      style={{ background: "var(--danger-soft)", borderColor: "color-mix(in srgb, var(--danger) 28%, transparent)" }}
      role="alert"
    >
      <Icon name="alert" size={18} style={{ color: "var(--danger)" }} className="mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="text-sm font-semibold" style={{ color: "var(--danger)" }}>
          {t("common.cannotLoad")}
        </div>
        <p className="text-xs mt-1 leading-relaxed" style={{ color: "var(--ink-soft)" }}>
          {error?.message || t("common.unknownError")}
        </p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-secondary btn-xs shrink-0">
          <Icon name="refresh" size={12} />
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}

export function LoadingBlock({ lines = 3, className = "" }) {
  const { t } = useI18n();
  return (
    <div className={`space-y-3 ${className}`} role="status" aria-label={t("common.loading")}>
      {Array.from({ length: lines }).map((_, index) => (
        <div
          key={index}
          className="skeleton h-4"
          style={{ width: `${Math.max(42, 100 - index * 14)}%` }}
        />
      ))}
    </div>
  );
}

export function SkeletonCard({ height = 108 }) {
  return <div className="skeleton w-full" style={{ height }} />;
}

export function Spinner({ size = 16 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      className="animate-spin shrink-0"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Toggle({ checked, onChange, label, description, disabled = false }) {
  return (
    <label className={`flex items-start justify-between gap-4 ${disabled ? "opacity-60" : "cursor-pointer"}`}>
      <span>
        <span className="block text-sm font-medium" style={{ color: "var(--ink)" }}>
          {label}
        </span>
        {description && (
          <span className="block text-xs mt-0.5 leading-relaxed" style={{ color: "var(--muted)" }}>
            {description}
          </span>
        )}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => !disabled && onChange?.(!checked)}
        className="relative h-6 w-11 rounded-full shrink-0 transition"
        style={{ background: checked ? "var(--accent)" : "var(--border-strong)" }}
      >
        <span
          className="absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all"
          style={{ left: checked ? "22px" : "2px" }}
        />
      </button>
    </label>
  );
}

export function Tabs({ tabs, active, onChange, className = "" }) {
  return (
    <div
      className={`inline-flex items-center gap-1 rounded-xl border p-1 ${className}`}
      style={{ background: "var(--surface-muted)", borderColor: "var(--border)" }}
      role="tablist"
    >
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={active === tab.id}
          onClick={() => onChange(tab.id)}
          className="rounded-lg px-3 py-1.5 text-xs font-semibold transition"
          style={
            active === tab.id
              ? { background: "var(--surface)", color: "var(--ink)", boxShadow: "var(--shadow-sm)" }
              : { color: "var(--muted)" }
          }
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onClose, title, description, children, footer, wide = false }) {
  const { t } = useI18n();
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <button
        type="button"
        aria-label={t("common.close")}
        className="absolute inset-0 bg-black/55 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <div
        className={`card-raised relative w-full ${wide ? "max-w-4xl" : "max-w-xl"} max-h-[90vh] flex flex-col animate-fade-up`}
      >
        <div className="flex items-start justify-between gap-3 border-b px-5 py-4" style={{ borderColor: "var(--border)" }}>
          <div>
            <h2 className="text-sm font-bold" style={{ color: "var(--ink)" }}>{title}</h2>
            {description && (
              <p className="text-xs mt-1" style={{ color: "var(--muted)" }}>{description}</p>
            )}
          </div>
          <button type="button" onClick={onClose} className="btn btn-ghost btn-xs" aria-label={t("common.close")}>
            <Icon name="close" size={16} />
          </button>
        </div>
        <div className="p-5 overflow-y-auto scroll-thin">{children}</div>
        {footer && (
          <div className="border-t px-5 py-3 flex justify-end gap-2" style={{ borderColor: "var(--border)" }}>
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

export function DataList({ items, columns = 2 }) {
  return (
    <dl className={`grid gap-x-6 gap-y-3 ${columns === 1 ? "grid-cols-1" : "grid-cols-1 sm:grid-cols-2"}`}>
      {items.filter(Boolean).map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-[10px] font-bold uppercase tracking-wider" style={{ color: "var(--muted)" }}>
            {label}
          </dt>
          <dd className="text-xs mt-0.5 break-words" style={{ color: "var(--ink-soft)" }}>
            {value || "—"}
          </dd>
        </div>
      ))}
    </dl>
  );
}