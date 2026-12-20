import { useCallback, useMemo, useRef, useState } from "react";
import { useI18n } from "../../i18n/i18nContext";
import Icon from "./Icon";
import { ToastContext } from "./toastContext";

let idCounter = 0;

export function ToastProvider({ children }) {
  const { t } = useI18n();
  const [toasts, setToasts] = useState([]);
  const timers = useRef(new Map());

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
    const timer = timers.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
  }, []);

  const push = useCallback(
    (message, { tone = "info", duration = 3600 } = {}) => {
      const id = ++idCounter;
      setToasts((current) => [...current.slice(-3), { id, message, tone }]);
      const timer = setTimeout(() => dismiss(id), duration);
      timers.current.set(id, timer);
      return id;
    },
    [dismiss],
  );

  const value = useMemo(
    () => ({
      toast: push,
      success: (message, options) => push(message, { ...options, tone: "success" }),
      error: (message, options) => push(message, { ...options, tone: "danger" }),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-5 right-5 z-[70] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2 no-print" aria-live="polite">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className="card-raised flex items-start gap-3 p-3.5 animate-fade-up"
            role="status"
          >
            <div
              className="h-7 w-7 rounded-lg flex items-center justify-center shrink-0"
              style={{
                background:
                  toast.tone === "danger"
                    ? "var(--danger-soft)"
                    : toast.tone === "success"
                      ? "var(--success-soft)"
                      : "var(--info-soft)",
                color:
                  toast.tone === "danger"
                    ? "var(--danger)"
                    : toast.tone === "success"
                      ? "var(--success)"
                      : "var(--info)",
              }}
            >
              <Icon name={toast.tone === "danger" ? "alert" : toast.tone === "success" ? "check" : "info"} size={15} />
            </div>
            <p className="text-xs leading-relaxed flex-1 pt-0.5" style={{ color: "var(--ink-soft)" }}>
              {toast.message}
            </p>
            <button type="button" className="btn btn-ghost btn-xs -mr-1" onClick={() => dismiss(toast.id)} aria-label={t("common.closeNotification")}>
              <Icon name="close" size={13} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

