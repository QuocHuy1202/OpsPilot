import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import enCommon from "./locales/en/common.json";
import viCommon from "./locales/vi/common.json";

const STORAGE_KEY = "opspilot.lang";

function detectInitialLanguage(): "en" | "vi" {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "vi") return saved;
    const nav = window.navigator.language.toLowerCase();
    if (nav.startsWith("en")) return "en";
    if (nav.startsWith("vi")) return "vi";
  } catch {
    // Fallback to Vietnamese when window/localStorage is unavailable
  }
  return "vi";
}

void i18n.use(initReactI18next).init({
  resources: {
    en: { common: enCommon },
    vi: { common: viCommon },
  },
  lng: detectInitialLanguage(),
  fallbackLng: "vi",
  defaultNS: "common",
  interpolation: {
    escapeValue: false,
  },
});

export function setAppLanguage(lang: "en" | "vi"): void {
  void i18n.changeLanguage(lang);
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
    document.documentElement.lang = lang;
  } catch {
    // Ignore storage errors
  }
}

export default i18n;
