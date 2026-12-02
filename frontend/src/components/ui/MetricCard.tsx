import type { ReactNode } from "react";

interface MetricCardProps {
  label: string;
  value: string | number;
  hint?: string;
  icon?: ReactNode;
  tone?: "default" | "success" | "warning" | "danger";
}

export function MetricCard({ label, value, hint, icon, tone = "default" }: MetricCardProps) {
  const valueColor =
    tone === "success"
      ? "text-emerald-500"
      : tone === "warning"
        ? "text-amber-500"
        : tone === "danger"
          ? "text-rose-500"
          : "text-[var(--text-primary)]";

  return (
    <div className="opspilot-surface rounded-xl p-4 space-y-1.5">
      <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
        <span>{label}</span>
        {icon}
      </div>
      <div className={`text-2xl font-semibold tracking-tight ${valueColor}`}>{value}</div>
      {hint && <div className="text-xs text-[var(--text-muted)]">{hint}</div>}
    </div>
  );
}
