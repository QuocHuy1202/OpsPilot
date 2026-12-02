import { AlertCircle, ChevronDown, Inbox, RefreshCw } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

export function LoadingSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3 animate-pulse" aria-busy="true">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-14 rounded-xl bg-[var(--bg-elevated)] border border-[var(--border-subtle)]"
        />
      ))}
    </div>
  );
}

export function FriendlyEmptyState({
  title,
  description,
  action,
}: {
  title?: string;
  description: string;
  action?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <div className="opspilot-surface rounded-xl p-8 text-center space-y-3">
      <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-[var(--bg-elevated)] text-[var(--text-secondary)]">
        <Inbox className="h-5 w-5" />
      </div>
      <div className="space-y-1">
        <h3 className="text-sm font-medium text-[var(--text-primary)]">
          {title || t("states.emptyTitle")}
        </h3>
        <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">{description}</p>
      </div>
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}

export function FriendlyErrorState({
  message,
  technicalDetail,
  onRetry,
}: {
  message: string;
  technicalDetail?: string;
  onRetry?: () => void;
}) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 space-y-2 text-xs">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2 text-rose-400">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-medium">{t("states.errorTitle")}</div>
            <p className="text-[var(--text-secondary)] mt-0.5">{message}</p>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2.5 py-1 text-rose-400 hover:bg-rose-500/15"
          >
            <RefreshCw className="h-3 w-3" />
            {t("states.retry")}
          </button>
        )}
      </div>
      {technicalDetail && (
        <div>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1 text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <ChevronDown
              className={`h-3 w-3 transition-transform ${expanded ? "rotate-180" : ""}`}
            />
            {t("states.technicalDetails")}
          </button>
          {expanded && (
            <pre className="mt-1.5 overflow-x-auto rounded bg-black/30 p-2 text-[11px] text-[var(--text-secondary)]">
              {technicalDetail}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
