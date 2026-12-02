import { AlertTriangle, CheckCircle2, Clock, HelpCircle, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

type Tone = "success" | "warning" | "danger" | "info" | "neutral";

const STATUS_TONE: Record<string, Tone> = {
  COMPLETED: "success",
  HEALTHY: "success",
  Healthy: "success",
  RESOLVED: "success",
  APPROVED: "success",
  READY: "success",
  INTERACTIVE_READY: "info",
  WAITING_FOR_USER: "warning",
  WAITING_FOR_APPROVAL: "warning",
  PENDING: "warning",
  ACKNOWLEDGED: "warning",
  DEGRADED: "warning",
  Degraded: "warning",
  RUNNING: "info",
  QUEUED: "info",
  FIRING: "danger",
  FAILED: "danger",
  REJECTED: "danger",
  EXTERNAL_RUNTIME_UNAVAILABLE: "danger",
  EVIDENCE_INSUFFICIENT: "warning",
  CANCELLED: "neutral",
  OPEN: "warning",
  open: "warning",
};

const TONE_CLASSES: Record<Tone, string> = {
  success: "bg-emerald-500/15 text-emerald-500 border-emerald-500/30",
  warning: "bg-amber-500/15 text-amber-500 border-amber-500/30",
  danger: "bg-rose-500/15 text-rose-500 border-rose-500/30",
  info: "bg-blue-500/15 text-blue-500 border-blue-500/30",
  neutral: "bg-zinc-500/15 text-[var(--text-secondary)] border-[var(--border-subtle)]",
};

export function StatusBadge({
  status,
  showRawTooltip = true,
}: {
  status: string;
  showRawTooltip?: boolean;
}) {
  const { t } = useTranslation();
  const normalized = status.toUpperCase();
  const tone = STATUS_TONE[status] ?? STATUS_TONE[normalized] ?? "neutral";
  const label = t(`status.${normalized}`, { defaultValue: status });

  const Icon =
    tone === "success"
      ? CheckCircle2
      : tone === "danger"
        ? XCircle
        : tone === "warning"
          ? AlertTriangle
          : tone === "info"
            ? Clock
            : HelpCircle;

  return (
    <span
      title={showRawTooltip ? status : undefined}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
