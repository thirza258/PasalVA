import { createContext, useContext } from "react";
import { DEFAULT_LOCALE, normalizeLocale, resolveText, translate } from "../lib/i18n";

export const I18nContext = createContext(null);

export function useI18n() {
  const context = useContext(I18nContext);
  if (!context) {
    return {
      locale: DEFAULT_LOCALE,
      isEnglish: false,
      setLocale: () => {},
      toggleLocale: () => {},
      t: (key, fallback) => translate(DEFAULT_LOCALE, key, fallback),
      tx: (idText, enText) => resolveText(DEFAULT_LOCALE, idText, enText),
    };
  }
  return {
    ...context,
    locale: normalizeLocale(context.locale),
  };
}
