import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, ArrowRight, Bot, CheckCircle2, ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  FriendlyEmptyState,
  FriendlyErrorState,
  LoadingSkeleton,
} from "../components/ui/DataState";
import { MetricCard } from "../components/ui/MetricCard";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function DashboardPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();

  const overviewQuery = useQuery({
    queryKey: ["dashboard-overview", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardOverview(activeWorkspaceId!, "7d"),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 30000,
  });

  if (!activeWorkspaceId) return <LoadingSkeleton rows={3} />;
  if (overviewQuery.isLoading) return <LoadingSkeleton rows={4} />;
  if (overviewQuery.isError || !overviewQuery.data) {
    return (
      <FriendlyErrorState
        message={
          overviewQuery.error instanceof Error
            ? overviewQuery.error.message
            : t("states.errorTitle")
        }
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data;
  const isHealthy = data.counts.open_incidents === 0 && data.counts.pending_approvals === 0;
  const chartData = Object.entries(data.investigation_status_breakdown).map(([name, count]) => ({
    name: t(`status.${name.toUpperCase()}`, { defaultValue: name }),
    count,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("dashboard.title")}
        subtitle={t("dashboard.subtitle")}
        actions={
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            {t("dashboard.askAssistant")}
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        }
      />

      {/* 3 Immediate Questions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="opspilot-surface rounded-xl p-4 space-y-2">
          <div className="text-xs font-medium text-[var(--text-secondary)]">
            1. {t("dashboard.qHealthy")}
          </div>
          <StatusBadge status={isHealthy ? "HEALTHY" : "DEGRADED"} />
          <p className="text-xs text-[var(--text-secondary)]">
            {isHealthy ? t("dashboard.healthyBanner") : t("dashboard.degradedBanner")}
          </p>
        </div>

        <div className="opspilot-surface rounded-xl p-4 space-y-2">
          <div className="text-xs font-medium text-[var(--text-secondary)]">
            2. {t("dashboard.qAttention")}
          </div>
          <div className="text-lg font-semibold text-[var(--text-primary)]">
            {data.counts.open_incidents} {t("dashboard.openIncidents")} ·{" "}
            {data.counts.pending_approvals} {t("dashboard.pendingApprovals")}
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            {data.counts.blocked_remediations} blocked /{" "}
            {data.counts.external_or_cleanup_recoveries} external
          </p>
        </div>

        <div className="opspilot-surface rounded-xl p-4 space-y-2">
          <div className="text-xs font-medium text-[var(--text-secondary)]">
            3. {t("dashboard.qNext")}
          </div>
          <div className="flex flex-wrap gap-2 pt-1">
            {data.counts.pending_approvals > 0 ? (
              <Link
                to="/approvals"
                className="inline-flex items-center gap-1 rounded-lg bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-500 hover:bg-amber-500/30"
              >
                {t("dashboard.reviewApprovals")}
              </Link>
            ) : (
              <Link
                to="/"
                className="inline-flex items-center gap-1 rounded-lg bg-[var(--accent-soft)] px-3 py-1.5 text-xs font-medium text-[var(--accent-primary)]"
              >
                {t("dashboard.askAssistant")}
              </Link>
            )}
          </div>
        </div>
      </div>

      {/* Concise KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label={t("dashboard.openIncidents")}
          value={data.counts.open_incidents}
          tone={data.counts.open_incidents > 0 ? "warning" : "success"}
          icon={<AlertTriangle className="h-4 w-4 text-amber-500" />}
        />
        <MetricCard
          label={t("dashboard.activeInvestigations")}
          value={data.counts.active_investigations}
          icon={<Bot className="h-4 w-4 text-[var(--accent-primary)]" />}
        />
        <MetricCard
          label={t("dashboard.pendingApprovals")}
          value={data.counts.pending_approvals}
          tone={data.counts.pending_approvals > 0 ? "warning" : "default"}
          icon={<ShieldCheck className="h-4 w-4 text-amber-500" />}
        />
        <MetricCard
          label={t("dashboard.completedInvestigations")}
          value={data.counts.completed_investigations}
          hint={`Agent-remediated: ${data.counts.agent_remediated_recoveries}`}
          tone="success"
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-500" />}
        />
      </div>

      {/* Chart + Recent Incidents */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="opspilot-surface rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                {t("dashboard.trendTitle")}
              </h2>
              <p className="text-xs text-[var(--text-muted)]">{t("dashboard.trendRange")}</p>
            </div>
            <Activity className="h-4 w-4 text-[var(--accent-primary)]" />
          </div>
          {chartData.length === 0 ? (
            <FriendlyEmptyState description={t("states.emptyTitle")} />
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#3f3f46" opacity={0.35} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar
                    dataKey="count"
                    name={t("nav.investigations")}
                    fill="#3b82f6"
                    radius={[6, 6, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="opspilot-surface rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            {t("dashboard.recentIncidents")}
          </h2>
          {data.recent_incidents.length === 0 ? (
            <FriendlyEmptyState description={t("dashboard.healthyBanner")} />
          ) : (
            <div className="space-y-2 text-xs">
              {data.recent_incidents.slice(0, 5).map((inc) => (
                <Link
                  key={inc.id}
                  to="/incidents"
                  className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 hover:border-[var(--accent-primary)]"
                >
                  <span className="font-medium text-[var(--text-primary)] truncate">
                    {inc.title}
                  </span>
                  <StatusBadge status={inc.status} />
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
