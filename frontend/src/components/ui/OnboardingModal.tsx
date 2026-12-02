import { Sparkles, X } from "lucide-react";
import { useTranslation } from "react-i18next";

export function OnboardingModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  if (!open) return null;

  const steps = t("help.steps", { returnObjects: true }) as string[];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-title"
    >
      <div className="opspilot-surface w-full max-w-lg rounded-2xl p-6 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-primary)]">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="onboarding-title"
                className="text-base font-semibold text-[var(--text-primary)]"
              >
                {t("help.title")}
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">{t("help.subtitle")}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("app.skipOnboarding")}
            className="rounded-lg p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <ul className="space-y-2.5 text-sm text-[var(--text-primary)]">
          {Array.isArray(steps) &&
            steps.map((step, i) => (
              <li
                key={i}
                className="rounded-xl bg-[var(--bg-elevated)] border border-[var(--border-subtle)] px-3.5 py-2.5 text-xs leading-relaxed"
              >
                {step}
              </li>
            ))}
        </ul>

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            {t("app.skipOnboarding")}
          </button>
        </div>
      </div>
    </div>
  );
}
