import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Search, Sparkles } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import {
  FriendlyEmptyState,
  FriendlyErrorState,
  LoadingSkeleton,
} from "../components/ui/DataState";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ServicesPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("");
  const [showRawSandbox, setShowRawSandbox] = useState(false);

  const servicesQuery = useQuery({
    queryKey: ["dashboard-services", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardServices(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId || servicesQuery.isLoading) return <LoadingSkeleton rows={4} />;
  if (servicesQuery.isError || !servicesQuery.data) {
    return (
      <FriendlyErrorState
        message={
          servicesQuery.error instanceof Error
            ? servicesQuery.error.message
            : t("states.errorTitle")
        }
        onRetry={() => void servicesQuery.refetch()}
      />
    );
  }

  const { services, sandbox_status } = servicesQuery.data;
  const filtered = services.filter((s) =>
    `${s.name} ${s.environment}`.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("services.title")}
        subtitle={t("services.subtitle")}
        actions={
          <div className="opspilot-input flex items-center gap-2 rounded-lg px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder={t("services.search")}
              className="bg-transparent text-xs focus:outline-none"
            />
          </div>
        }
      />

      {filtered.length === 0 ? (
        <FriendlyEmptyState description={t("services.subtitle")} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((svc) => (
            <div key={svc.id} className="opspilot-surface rounded-xl p-4 space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-[var(--text-primary)]">{svc.name}</div>
                  <div className="text-[11px] text-[var(--text-muted)]">{svc.environment}</div>
                </div>
                <StatusBadge status={svc.open_incidents > 0 ? "DEGRADED" : "HEALTHY"} />
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-lg bg-[var(--bg-elevated)] p-2.5">
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    {t("dashboard.openIncidents")}
                  </div>
                  <div className="font-semibold text-[var(--text-primary)]">
                    {svc.open_incidents}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    {t("services.responseTime")}
                  </div>
                  <div className="font-semibold text-[var(--text-primary)]">
                    {t("services.unavailableMetric")}
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() =>
                  navigate(
                    `/?service=${encodeURIComponent(svc.name)}&prompt=${encodeURIComponent(
                      `Investigate why ${svc.name} is slow`,
                    )}`,
                  )
                }
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-soft)] px-3 py-2 font-medium text-[var(--accent-primary)] hover:opacity-90"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {t("services.investigateAi")}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="opspilot-surface rounded-xl p-4 text-xs">
        <button
          type="button"
          onClick={() => setShowRawSandbox((v) => !v)}
          className="flex items-center gap-1.5 font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <ChevronDown
            className={`h-4 w-4 transition-transform ${showRawSandbox ? "rotate-180" : ""}`}
          />
          {t("states.technicalDetails")} (Sandbox)
        </button>
        {showRawSandbox && (
          <pre className="mt-3 overflow-x-auto rounded-lg bg-[var(--bg-canvas)] p-3 font-mono text-[11px] text-[var(--text-secondary)]">
            {JSON.stringify(sandbox_status, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}
