import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ErrorState, LoadingState } from "../components/StateViews";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ApprovalsPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId, user } = useAuth();
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);

  const approvalsQuery = useQuery({
    queryKey: ["remediation-approvals", activeWorkspaceId],
    queryFn: () => apiClient.listRemediationApprovals(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const approveMut = useMutation({
    mutationFn: (approvalId: string) =>
      apiClient.approveRemediation(activeWorkspaceId!, approvalId),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({
        queryKey: ["remediation-approvals", activeWorkspaceId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["layout-overview-badge", activeWorkspaceId],
      });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Approval failed"),
  });

  const rejectMut = useMutation({
    mutationFn: (approvalId: string) => apiClient.rejectRemediation(activeWorkspaceId!, approvalId),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({
        queryKey: ["remediation-approvals", activeWorkspaceId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["layout-overview-badge", activeWorkspaceId],
      });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Rejection failed"),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (approvalsQuery.isLoading) return <LoadingState label="Loading approval inbox..." />;
  if (approvalsQuery.isError || !approvalsQuery.data) {
    return (
      <ErrorState
        message={
          approvalsQuery.error instanceof Error
            ? approvalsQuery.error.message
            : "Failed to load approvals."
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t("approvals.title")} subtitle={t("approvals.subtitle")} />

      {actionError && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {actionError}
        </div>
      )}

      {approvalsQuery.data.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-xs text-slate-400">
          No remediation approval requests in this workspace yet.
        </div>
      ) : (
        <div className="space-y-3">
          {approvalsQuery.data.map((item) => {
            const isSelfRequested = user?.id === item.requested_by;
            return (
              <div
                key={item.id}
                className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-wrap items-center justify-between gap-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={item.status} />
                    <span className="font-semibold text-sm text-slate-100">
                      {item.action_id || "Remediation Plan"}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-emerald-300">
                      {item.status}
                    </span>
                    <span className="text-slate-400">v{item.plan_version}</span>
                  </div>
                  <div className="font-mono text-[11px] text-slate-400">
                    plan_hash: {item.plan_hash}
                  </div>
                  <div className="text-slate-400">
                    Investigation: {item.investigation_id} | Expires:{" "}
                    {item.expires_at ? new Date(item.expires_at).toLocaleString() : "N/A"}
                  </div>
                </div>

                {item.status === "PENDING" && (
                  <div className="flex items-center gap-2">
                    <StatusBadge status={item.status} />
                    {isSelfRequested && (
                      <span className="text-[11px] text-amber-300">
                        Self-approval blocked by RBAC
                      </span>
                    )}
                    <button
                      type="button"
                      disabled={isSelfRequested || approveMut.isPending}
                      onClick={() => approveMut.mutate(item.id)}
                      className="rounded-lg bg-emerald-500 px-3 py-1.5 font-medium text-slate-950 disabled:opacity-40"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={rejectMut.isPending}
                      onClick={() => rejectMut.mutate(item.id)}
                      className="rounded-lg border border-rose-500/50 px-3 py-1.5 font-medium text-rose-300 hover:bg-rose-500/10"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
