import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Play, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FriendlyEmptyState, LoadingSkeleton } from "../components/ui/DataState";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ScheduledTasksPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();

  const [name, setName] = useState("Daily System Health Check");
  const [preset, setPreset] = useState("3600");
  const [customSeconds, setCustomSeconds] = useState("300");

  const jobsQuery = useQuery({
    queryKey: ["scheduled-jobs", activeWorkspaceId],
    queryFn: () => apiClient.listScheduledJobs(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const intervalSeconds = preset === "custom" ? Number(customSeconds) || 300 : Number(preset);

  const createMut = useMutation({
    mutationFn: () =>
      apiClient.createScheduledJob(activeWorkspaceId!, {
        name,
        job_type: "PERIODIC_HEALTH_CHECK",
        interval_seconds: intervalSeconds,
        service_name: "orders-api-sandbox",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scheduled-jobs", activeWorkspaceId] });
    },
  });

  const triggerMut = useMutation({
    mutationFn: (jobId: string) => apiClient.triggerScheduledJob(activeWorkspaceId!, jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scheduled-jobs", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["notifications", activeWorkspaceId] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader title={t("scheduledTasks.title")} subtitle={t("scheduledTasks.subtitle")} />

      <div className="opspilot-surface rounded-xl p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={t("scheduledTasks.createTask")}
            className="opspilot-input md:col-span-2 rounded-lg px-3 py-2"
          />
          <select
            aria-label={t("scheduledTasks.frequency")}
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            className="opspilot-input rounded-lg px-3 py-2"
          >
            <option value="300">{t("scheduledTasks.every5m")}</option>
            <option value="3600">{t("scheduledTasks.hourly")}</option>
            <option value="86400">{t("scheduledTasks.daily")}</option>
            <option value="604800">{t("scheduledTasks.weekly")}</option>
            <option value="custom">{t("scheduledTasks.custom")}</option>
          </select>
          <button
            type="button"
            onClick={() => createMut.mutate()}
            disabled={!activeWorkspaceId || createMut.isPending}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-4 py-2 font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            <Plus className="h-4 w-4" />
            {t("scheduledTasks.createTask")}
          </button>
        </div>

        {preset === "custom" && (
          <div className="flex items-center gap-2 text-xs">
            <label className="text-[var(--text-secondary)]">{t("scheduledTasks.custom")}:</label>
            <input
              type="number"
              min={30}
              value={customSeconds}
              onChange={(e) => setCustomSeconds(e.target.value)}
              className="opspilot-input w-32 rounded-lg px-3 py-1.5"
            />
          </div>
        )}
      </div>

      {jobsQuery.isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : (jobsQuery.data ?? []).length === 0 ? (
        <FriendlyEmptyState description={t("scheduledTasks.subtitle")} />
      ) : (
        <div className="space-y-3">
          {(jobsQuery.data ?? []).map((job) => (
            <div
              key={job.id}
              className="opspilot-surface rounded-xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
            >
              <div className="flex items-start gap-3">
                <CalendarClock className="h-5 w-5 text-[var(--accent-primary)] mt-0.5" />
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-[var(--text-primary)]">
                      {job.name}
                    </span>
                    <StatusBadge status={job.enabled ? "HEALTHY" : "CANCELLED"} />
                  </div>
                  <div className="text-[var(--text-secondary)]">
                    {t("scheduledTasks.nextRun")}: {new Date(job.next_run_at).toLocaleString()} ·{" "}
                    {t("scheduledTasks.timezone")}: UTC
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => triggerMut.mutate(job.id)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)]"
              >
                <Play className="h-3.5 w-3.5" />
                {t("scheduledTasks.runNow")}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
