import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, BellRing, CalendarClock, FileText, Play, Plus } from "lucide-react";
import { useState } from "react";
import { EmptyState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function MonitoringPage() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();

  const [ruleName, setRuleName] = useState("Orders High Error Rate");
  const [ruleService, setRuleService] = useState("orders-api-sandbox");
  const [ruleMetric, setRuleMetric] = useState("http_error_rate");
  const [ruleThreshold, setRuleThreshold] = useState("0.05");
  const [rulePolicy, setRulePolicy] = useState("NOTIFY_ONLY");

  const [jobName, setJobName] = useState("Periodic Health Check");
  const [jobInterval, setJobInterval] = useState("300");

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

  const jobsQuery = useQuery({
    queryKey: ["scheduled-jobs", activeWorkspaceId],
    queryFn: () => apiClient.listScheduledJobs(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const reportQuery = useQuery({
    queryKey: ["operational-report", activeWorkspaceId],
    queryFn: () => apiClient.generateReport(activeWorkspaceId!, "CURRENT_SYSTEM_HEALTH"),
    enabled: Boolean(activeWorkspaceId),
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

  const createJobMut = useMutation({
    mutationFn: () =>
      apiClient.createScheduledJob(activeWorkspaceId!, {
        name: jobName,
        job_type: "PERIODIC_HEALTH_CHECK",
        interval_seconds: Number(jobInterval) || 300,
        service_name: ruleService,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scheduled-jobs", activeWorkspaceId] });
    },
  });

  const triggerJobMut = useMutation({
    mutationFn: (jobId: string) => apiClient.triggerScheduledJob(activeWorkspaceId!, jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scheduled-jobs", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["notifications", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["operational-report", activeWorkspaceId] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">
            Proactive Monitoring, Alerts &amp; Scheduled Tasks
          </h1>
          <p className="text-xs text-slate-400">
            Deterministic anomaly detection, deduplicated alerts, durable scheduled jobs, and
            workspace operational reports.
          </p>
        </div>
        {reportQuery.data && (
          <div className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs flex items-center gap-2">
            <FileText className="h-4 w-4 text-indigo-400" />
            <span className="text-slate-300">
              System:{" "}
              <strong className="text-white">{reportQuery.data.health_classification}</strong> |
              Open Incidents: {reportQuery.data.metrics.open_incidents ?? 0} | Firing Alerts:{" "}
              {reportQuery.data.metrics.firing_alerts ?? 0}
            </span>
          </div>
        )}
      </div>

      {/* Monitoring Rules */}
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-4">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <Activity className="h-4 w-4 text-emerald-400" />
          Monitoring Rules
        </div>
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2 text-xs">
          <input
            value={ruleName}
            onChange={(e) => setRuleName(e.target.value)}
            placeholder="Rule name"
            className="md:col-span-2 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          />
          <input
            value={ruleService}
            onChange={(e) => setRuleService(e.target.value)}
            placeholder="Service"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          />
          <select
            value={ruleMetric}
            onChange={(e) => setRuleMetric(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          >
            <option value="http_error_rate">http_error_rate</option>
            <option value="request_latency_p95_ms">request_latency_p95_ms</option>
            <option value="cpu_utilization">cpu_utilization</option>
            <option value="db_pool_utilization">db_pool_utilization</option>
          </select>
          <select
            value={rulePolicy}
            onChange={(e) => setRulePolicy(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          >
            <option value="NOTIFY_ONLY">NOTIFY_ONLY</option>
            <option value="CREATE_INCIDENT">CREATE_INCIDENT</option>
            <option value="CREATE_INCIDENT_AND_QUEUE_INVESTIGATION">
              CREATE_INCIDENT_AND_QUEUE_INVESTIGATION
            </option>
          </select>
          <input
            value={ruleThreshold}
            onChange={(e) => setRuleThreshold(e.target.value)}
            placeholder="Threshold"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          />
          <button
            type="button"
            onClick={() => createRuleMut.mutate()}
            disabled={!activeWorkspaceId || createRuleMut.isPending}
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> Add Rule
          </button>
        </div>

        {rulesQuery.isLoading ? (
          <LoadingState label="Loading monitoring rules..." />
        ) : (rulesQuery.data ?? []).length === 0 ? (
          <EmptyState title="No monitoring rules" description="Create a rule above." />
        ) : (
          <div className="space-y-2 text-xs">
            {(rulesQuery.data ?? []).map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 p-3"
              >
                <div>
                  <div className="font-medium text-white">{r.name}</div>
                  <div className="text-slate-400">
                    {r.service_name} · {r.metric_name} {r.comparison} {r.threshold} · Policy:{" "}
                    {r.auto_investigation_policy}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => evalRuleMut.mutate(r.id)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-200 hover:border-indigo-500"
                >
                  <Play className="h-3 w-3" /> Test Evaluate
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Alert Center */}
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <BellRing className="h-4 w-4 text-amber-400" />
          Alert Center
        </div>
        {alertsQuery.isLoading ? (
          <LoadingState label="Loading alerts..." />
        ) : (alertsQuery.data ?? []).length === 0 ? (
          <EmptyState title="No alerts" description="Evaluated anomalies appear here." />
        ) : (
          <div className="space-y-2 text-xs">
            {(alertsQuery.data ?? []).map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 p-3"
              >
                <div>
                  <div className="font-medium text-white">
                    [{a.status}] {a.service_name} ({a.severity})
                  </div>
                  <div className="text-slate-400">{a.summary}</div>
                </div>
                <div className="flex gap-2">
                  {a.status === "FIRING" && (
                    <button
                      type="button"
                      onClick={() => ackAlertMut.mutate(a.id)}
                      className="rounded bg-amber-500/20 px-2.5 py-1 text-amber-200 hover:bg-amber-500/30"
                    >
                      Acknowledge
                    </button>
                  )}
                  {a.status !== "RESOLVED" && (
                    <button
                      type="button"
                      onClick={() => resolveAlertMut.mutate(a.id)}
                      className="rounded bg-emerald-500/20 px-2.5 py-1 text-emerald-200 hover:bg-emerald-500/30"
                    >
                      Resolve
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Scheduled Jobs */}
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <CalendarClock className="h-4 w-4 text-indigo-400" />
          Scheduled Tasks
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <input
            value={jobName}
            onChange={(e) => setJobName(e.target.value)}
            placeholder="Job name"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          />
          <input
            value={jobInterval}
            onChange={(e) => setJobInterval(e.target.value)}
            placeholder="Interval (sec)"
            className="w-28 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
          />
          <button
            type="button"
            onClick={() => createJobMut.mutate()}
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> Add Scheduled Job
          </button>
        </div>
        {(jobsQuery.data ?? []).map((j) => (
          <div
            key={j.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
          >
            <div>
              <div className="font-medium text-white">{j.name}</div>
              <div className="text-slate-400">
                {j.job_type} · every {j.interval_seconds}s · next:{" "}
                {new Date(j.next_run_at).toLocaleString()}
              </div>
            </div>
            <button
              type="button"
              onClick={() => triggerJobMut.mutate(j.id)}
              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-200 hover:border-indigo-500"
            >
              <Play className="h-3 w-3" /> Run Now
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
