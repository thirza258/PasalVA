import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Minimal fetch lifecycle hook with cancellation, explicit loading/empty/error
 * states and a reload function. Pages use it instead of ad-hoc effects so
 * every data surface behaves consistently.
 */
export function useAsyncData(loader, deps = [], { enabled = true } = {}) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(Boolean(enabled));
  const [reloadKey, setReloadKey] = useState(0);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  useEffect(() => {
    if (!enabled) {
      setIsLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    let active = true;
    setIsLoading(true);
    setError(null);
    Promise.resolve()
      .then(() => loaderRef.current({ signal: controller.signal }))
      .then((value) => {
        if (!active) return;
        setData(value);
      })
      .catch((err) => {
        if (!active || err?.name === "AbortError") return;
        setError(err);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, reloadKey, ...deps]);

  const reload = useCallback(() => setReloadKey((value) => value + 1), []);
  return { data, error, isLoading, reload, setData };
}