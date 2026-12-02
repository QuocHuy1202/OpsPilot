import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function MemoryPage() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [memoryType, setMemoryType] = useState<string>("");
  const [searchText, setSearchText] = useState<string>("");
  const [actionError, setActionError] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["memories", activeWorkspaceId, memoryType],
    queryFn: () => apiClient.listMemories(activeWorkspaceId!, memoryType || undefined),
    enabled: Boolean(activeWorkspaceId),
  });

  const searchMutation = useMutation({
    mutationFn: (q: string) => apiClient.searchMemories(activeWorkspaceId!, q),
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "VERIFIED" | "REJECTED" }) =>
      apiClient.reviewMemory(activeWorkspaceId!, id, status),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["memories", activeWorkspaceId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const archiveMutation = useMutation({
    mutationFn: (id: string) => apiClient.archiveMemory(activeWorkspaceId!, id),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["memories", activeWorkspaceId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to inspect operational memories and runbooks."
      />
    );
  }

  const displayed =
    searchMutation.data && searchText.trim().length >= 2
      ? searchMutation.data.items.map((it) => it.memory)
      : (listQuery.data ?? []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Operational Memory Center</h1>
        <p className="mt-1 text-sm text-slate-400">
          Workspace-scoped episodic experiences, verified semantic patterns, and advisory runbooks.
        </p>
      </div>

      {actionError && <ErrorState message={actionError} />}

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={memoryType}
          onChange={(e) => setMemoryType(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200"
        >
          <option value="">All Memory Types</option>
          <option value="EPISODIC">EPISODIC</option>
          <option value="SEMANTIC">SEMANTIC</option>
          <option value="PROCEDURAL">PROCEDURAL (Runbooks)</option>
        </select>

        <input
          type="text"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          placeholder="Search symptoms, root causes, services..."
          className="flex-1 min-w-60 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200"
        />
        <button
          type="button"
          disabled={searchText.trim().length < 2 || searchMutation.isPending}
          onClick={() => searchMutation.mutate(searchText.trim())}
          className="rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          Search Memory
        </button>
      </div>

      {searchMutation.data && (
        <div className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-300">
          Retrieval mode:{" "}
          <span className="font-mono text-emerald-300">{searchMutation.data.retrieval_mode}</span> |
          Semantic embeddings:{" "}
          <span className="font-mono text-amber-300">{searchMutation.data.semantic_status}</span> |
          Results: {searchMutation.data.items.length} / {searchMutation.data.total_candidates}
        </div>
      )}

      {listQuery.isLoading ? (
        <LoadingState label="Loading memories..." />
      ) : listQuery.isError ? (
        <ErrorState message={listQuery.error.message} />
      ) : displayed.length === 0 ? (
        <EmptyState
          title="No memories recorded yet"
          description="Verify an investigation outcome to extract episodic, semantic, and procedural memories."
        />
      ) : (
        <div className="space-y-3">
          {displayed.map((m) => (
            <div
              key={m.memory_id}
              className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-[11px] text-indigo-300">
                    {m.memory_type}
                  </span>
                  <span className="font-semibold text-white">{m.title}</span>
                </div>
                <span className="font-mono text-emerald-300">
                  {m.status} | {m.outcome_label}
                </span>
              </div>
              <p className="text-slate-300">{m.summary}</p>
              <div className="text-[11px] text-slate-500">
                Service: {m.service_name} | ID: {m.memory_id}
              </div>
              <div className="flex gap-2 pt-1">
                {m.status === "REVIEW_REQUIRED" && (
                  <button
                    type="button"
                    disabled={reviewMutation.isPending}
                    onClick={() => reviewMutation.mutate({ id: m.memory_id, status: "VERIFIED" })}
                    className="rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-500"
                  >
                    Approve & Verify
                  </button>
                )}
                {m.status !== "ARCHIVED" && (
                  <button
                    type="button"
                    disabled={archiveMutation.isPending}
                    onClick={() => archiveMutation.mutate(m.memory_id)}
                    className="rounded bg-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-600"
                  >
                    Archive
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
