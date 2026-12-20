import { useCallback, useEffect, useMemo } from "react";
import { useLocalStorageState } from "../hooks/useLocalStorageState";
import { setFormatLocale } from "../lib/format";
import { DEFAULT_LOCALE, normalizeLocale, resolveText, translate } from "../lib/i18n";
import { I18nContext } from "./i18nContext";

export function I18nProvider({ children }) {
  const [rawLocale, setRawLocale] = useLocalStorageState("pasalva.locale", DEFAULT_LOCALE);
  const locale = normalizeLocale(rawLocale);

  // Sync formatter state during render so child formatters read the active
  // locale on the very first pass after toggling.
  setFormatLocale(locale);

  useEffect(() => {
    document.documentElement.lang = locale;
    if (rawLocale !== locale) setRawLocale(locale);
  }, [locale, rawLocale, setRawLocale]);

  const setLocale = useCallback(
    (next) => {
      const resolved = normalizeLocale(next);
      setFormatLocale(resolved);
      setRawLocale(resolved);
    },
    [setRawLocale],
  );

  const toggleLocale = useCallback(() => {
    setRawLocale((current) => {
      const next = normalizeLocale(current) === "en" ? "id" : "en";
      setFormatLocale(next);
      return next;
    });
  }, [setRawLocale]);

  const value = useMemo(
    () => ({
      locale,
      isEnglish: locale === "en",
      setLocale,
      toggleLocale,
      t: (key, fallback) => translate(locale, key, fallback),
      tx: (idText, enText) => resolveText(locale, idText, enText),
    }),
    [locale, setLocale, toggleLocale],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
