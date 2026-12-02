import { Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { setAppLanguage } from "../i18n";
import { ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function LoginPage() {
  const { t, i18n } = useTranslation();
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const currentLang = i18n.language.startsWith("en") ? "en" : "vi";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/", { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError(t("auth.apiUnreachable"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-canvas)] p-6">
      <div className="opspilot-surface w-full max-w-md rounded-2xl p-8 space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--accent-primary)] text-white">
              <Sparkles className="h-5 w-5" />
            </div>
            <span className="text-base font-semibold text-[var(--text-primary)]">
              {t("app.name")}
            </span>
          </div>
          <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setAppLanguage("vi")}
              className={`rounded-md px-2 py-1 font-medium ${
                currentLang === "vi"
                  ? "bg-[var(--accent-primary)] text-white"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              VI
            </button>
            <button
              type="button"
              onClick={() => setAppLanguage("en")}
              className={`rounded-md px-2 py-1 font-medium ${
                currentLang === "en"
                  ? "bg-[var(--accent-primary)] text-white"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              EN
            </button>
          </div>
        </div>

        <div>
          <h1 className="text-xl font-semibold text-[var(--text-primary)]">{t("auth.title")}</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("auth.subtitle")}</p>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-400">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="email"
              className="block text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("auth.email")}
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="investigator@opspilot.local"
              className="opspilot-input mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="password"
              className="block text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("auth.password")}
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="opspilot-input mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            {submitting ? t("auth.signingIn") : t("auth.signIn")}
          </button>
        </form>
      </div>
    </div>
  );
}
