import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, BellRing, Play, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FriendlyEmptyState, LoadingSkeleton } from "../components/ui/DataState";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function MonitoringPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();

  const [ruleName, setRuleName] = useState("Orders High Error Rate");
  const [ruleService, setRuleService] = useState("orders-api-sandbox");
  const [ruleMetric, setRuleMetric] = useState("http_error_rate");
  const [ruleThreshold, setRuleThreshold] = useState("0.05");
  const [rulePolicy, setRulePolicy] = useState("NOTIFY_ONLY");

  const rulesQuery = useQuery({
    queryKey: ["monitoring-rules", activeWorkspaceId],
    queryFn: () => apiClient.listMonitoringRules(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const alertsQuery = useQuery({
    queryKey: ["monitoring-alerts", activeWorkspaceId],
    queryFn: () => apiClient.listMonitoringAlerts(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 15000,
  });

  const createRuleMut = useMutation({
    mutationFn: () =>
      apiClient.createMonitoringRule(activeWorkspaceId!, {
        name: ruleName,
        service_name: ruleService,
        metric_name: ruleMetric,
        comparison: "gt",
        threshold: Number(ruleThreshold) || 0.05,
        severity: "high",
        auto_investigation_policy: rulePolicy,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["monitoring-rules", activeWorkspaceId] });
    },
  });

  const evalRuleMut = useMutation({
    mutationFn: (ruleId: string) =>
      apiClient.evaluateMonitoringRule(activeWorkspaceId!, ruleId, {
        samples: [0.12],
        telemetry_available: true,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["monitoring-alerts", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["notifications", activeWorkspaceId] });
    },
  });

  const ackAlertMut = useMutation({
    mutationFn: (alertId: string) => apiClient.ackMonitoringAlert(activeWorkspaceId!, alertId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["monitoring-alerts", activeWorkspaceId] });
    },
  });

  const resolveAlertMut = useMutation({
    mutationFn: (alertId: string) => apiClient.resolveMonitoringAlert(activeWorkspaceId!, alertId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["monitoring-alerts", activeWorkspaceId] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader title={t("monitoring.title")} subtitle={t("monitoring.subtitle")} />

      <div className="opspilot-elevated rounded-xl px-4 py-2.5 text-xs text-[var(--text-secondary)]">
        {t("monitoring.missingTelemetryNote")}
      </div>

      {/* Active Alerts */}
      <section className="opspilot-surface rounded-xl p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
          <BellRing className="h-4 w-4 text-amber-500" />
          {t("monitoring.activeAlerts")}
        </div>
        {alertsQuery.isLoading ? (
          <LoadingSkeleton rows={2} />
        ) : (alertsQuery.data ?? []).length === 0 ? (
          <FriendlyEmptyState description={t("dashboard.healthyBanner")} />
        ) : (
          <div className="space-y-2 text-xs">
            {(alertsQuery.data ?? []).map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-[var(--text-primary)]">
                      {a.service_name}
                    </span>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className="text-[var(--text-secondary)]">{a.summary}</div>
                </div>
                <div className="flex gap-2">
                  {a.status === "FIRING" && (
                    <button
                      type="button"
                      onClick={() => ackAlertMut.mutate(a.id)}
                      className="rounded-lg bg-amber-500/20 px-3 py-1.5 font-medium text-amber-500"
                    >
                      {t("monitoring.acknowledge")}
                    </button>
                  )}
                  {a.status !== "RESOLVED" && (
                    <button
                      type="button"
                      onClick={() => resolveAlertMut.mutate(a.id)}
                      className="rounded-lg bg-emerald-500/20 px-3 py-1.5 font-medium text-emerald-500"
                    >
                      {t("monitoring.resolve")}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Guided Rule Creation */}
      <section className="opspilot-surface rounded-xl p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
          <Activity className="h-4 w-4 text-[var(--accent-primary)]" />
          {t("monitoring.rules")}
        </div>

        <div className="rounded-xl bg-[var(--bg-elevated)] border border-[var(--border-subtle)] px-3.5 py-2.5 text-xs text-[var(--text-primary)]">
          {t("monitoring.rulePreview", {
            service: ruleService,
            metric: ruleMetric,
            threshold: ruleThreshold,
          })}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-6 gap-2.5 text-xs">
          <input
            value={ruleName}
            onChange={(e) => setRuleName(e.target.value)}
            placeholder="Rule name"
            className="opspilot-input md:col-span-2 rounded-lg px-3 py-2"
          />
          <input
            value={ruleService}
            onChange={(e) => setRuleService(e.target.value)}
            placeholder="Service"
            className="opspilot-input rounded-lg px-3 py-2"
          />
          <select
            value={ruleMetric}
            onChange={(e) => setRuleMetric(e.target.value)}
            className="opspilot-input rounded-lg px-3 py-2"
          >
            <option value="http_error_rate">http_error_rate</option>
            <option value="request_latency_p95_ms">request_latency_p95_ms</option>
            <option value="cpu_utilization">cpu_utilization</option>
            <option value="db_pool_utilization">db_pool_utilization</option>
          </select>
          <input
            value={ruleThreshold}
            onChange={(e) => setRuleThreshold(e.target.value)}
            placeholder="Threshold"
            className="opspilot-input rounded-lg px-3 py-2"
          />
          <button
            type="button"
            onClick={() => createRuleMut.mutate()}
            disabled={!activeWorkspaceId || createRuleMut.isPending}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3 py-2 font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            <Plus className="h-3.5 w-3.5" /> {t("monitoring.createRule")}
          </button>
        </div>

        <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <span>Auto-investigation policy:</span>
          <select
            value={rulePolicy}
            onChange={(e) => setRulePolicy(e.target.value)}
            className="opspilot-input rounded-lg px-2.5 py-1"
          >
            <option value="NOTIFY_ONLY">NOTIFY_ONLY</option>
            <option value="CREATE_INCIDENT">CREATE_INCIDENT</option>
            <option value="CREATE_INCIDENT_AND_QUEUE_INVESTIGATION">
              CREATE_INCIDENT_AND_QUEUE_INVESTIGATION
            </option>
          </select>
        </div>

        {rulesQuery.isLoading ? (
          <LoadingSkeleton rows={2} />
        ) : (rulesQuery.data ?? []).length === 0 ? (
          <FriendlyEmptyState description={t("monitoring.subtitle")} />
        ) : (
          <div className="space-y-2 text-xs">
            {(rulesQuery.data ?? []).map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
              >
                <div>
                  <div className="font-semibold text-[var(--text-primary)]">{r.name}</div>
                  <div className="text-[var(--text-secondary)]">
                    {t("monitoring.rulePreview", {
                      service: r.service_name,
                      metric: r.metric_name,
                      threshold: r.threshold,
                    })}{" "}
                    ({r.auto_investigation_policy})
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => evalRuleMut.mutate(r.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)]"
                >
                  <Play className="h-3 w-3" /> {t("monitoring.testEvaluate")}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
