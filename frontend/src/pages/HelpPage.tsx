import { HelpCircle, Sparkles } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { OnboardingModal } from "../components/ui/OnboardingModal";
import { PageHeader } from "../components/ui/PageHeader";

export function HelpPage() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const steps = t("help.steps", { returnObjects: true }) as string[];

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("help.title")}
        subtitle={t("help.subtitle")}
        actions={
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {t("help.reopenOnboarding")}
          </button>
        }
      />

      <div className="opspilot-surface rounded-xl p-6 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
          <HelpCircle className="h-4 w-4 text-[var(--accent-primary)]" />
          <span>{t("help.title")}</span>
        </div>
        <div className="space-y-2.5">
          {Array.isArray(steps) &&
            steps.map((s, idx) => (
              <div
                key={idx}
                className="rounded-lg bg-[var(--bg-elevated)] border border-[var(--border-subtle)] px-4 py-3 text-sm text-[var(--text-primary)]"
              >
                {s}
              </div>
            ))}
        </div>
      </div>

      <OnboardingModal open={open} onClose={() => setOpen(false)} />
    </div>
  );
}
