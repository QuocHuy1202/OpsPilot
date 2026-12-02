import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FriendlyErrorState, LoadingSkeleton } from "../components/ui/DataState";
import { MetricCard } from "../components/ui/MetricCard";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ReportsPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const [reportType, setReportType] = useState("CURRENT_SYSTEM_HEALTH");

  const reportQuery = useQuery({
    queryKey: ["operational-report", activeWorkspaceId, reportType],
    queryFn: () => apiClient.generateReport(activeWorkspaceId!, reportType),
    enabled: Boolean(activeWorkspaceId),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("reports.title")}
        subtitle={t("reports.subtitle")}
        actions={
          <div className="flex items-center gap-2">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="opspilot-input rounded-lg px-3 py-1.5 text-xs"
            >
              <option value="CURRENT_SYSTEM_HEALTH">CURRENT_SYSTEM_HEALTH</option>
              <option value="DAILY_OPERATIONAL_SUMMARY">DAILY_OPERATIONAL_SUMMARY</option>
              <option value="WEEKLY_INCIDENT_SUMMARY">WEEKLY_INCIDENT_SUMMARY</option>
            </select>
            <button
              type="button"
              onClick={() => void reportQuery.refetch()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {t("reports.generate")}
            </button>
          </div>
        }
      />

      <div className="opspilot-elevated rounded-xl px-4 py-2.5 text-xs text-[var(--text-secondary)]">
        {t("reports.evalNotice")}
      </div>

      {reportQuery.isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : reportQuery.isError ? (
        <FriendlyErrorState
          message={t("states.errorTitle")}
          onRetry={() => void reportQuery.refetch()}
        />
      ) : (
        reportQuery.data && (
          <div className="space-y-4">
            <div className="opspilot-surface rounded-xl p-5 flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <div className="text-xs text-[var(--text-secondary)]">
                  {t("reports.healthClass")}
                </div>
                <StatusBadge status={reportQuery.data.health_classification} />
              </div>
              <p className="text-sm text-[var(--text-primary)]">{reportQuery.data.summary}</p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <MetricCard
                label={t("dashboard.openIncidents")}
                value={reportQuery.data.metrics.open_incidents ?? 0}
              />
              <MetricCard
                label={t("monitoring.activeAlerts")}
                value={reportQuery.data.metrics.firing_alerts ?? 0}
              />
              <MetricCard
                label={t("dashboard.completedInvestigations")}
                value={reportQuery.data.metrics.completed_investigations ?? 0}
              />
            </div>
          </div>
        )
      )}
    </div>
  );
}
