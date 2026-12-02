import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError, type ToolResultEnvelope } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

const CATEGORIES = ["all", "metrics", "logging", "database", "git", "service", "tracing"];

export function ToolPlaygroundPage() {
  const { user, activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");
  const [selectedToolName, setSelectedToolName] = useState<string>("");
  const [projectId, setProjectId] = useState<string>("");
  const [argsJson, setArgsJson] = useState("{}");
  const [lastResult, setLastResult] = useState<ToolResultEnvelope | null>(null);
  const [execError, setExecError] = useState<string | null>(null);

  const activeRole =
    user?.workspaces.find((w) => w.workspace_id === activeWorkspaceId)?.role ?? "viewer";
  const canExecute = activeRole !== "viewer";

  const toolsQuery = useQuery({
    queryKey: ["tools", activeWorkspaceId, category],
    queryFn: () =>
      apiClient.listTools(activeWorkspaceId!, category === "all" ? undefined : category),
    enabled: Boolean(activeWorkspaceId),
  });

  const projectsQuery = useQuery({
    queryKey: ["projects", activeWorkspaceId],
    queryFn: () => apiClient.listProjects(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const historyQuery = useQuery({
    queryKey: ["tool-calls", activeWorkspaceId],
    queryFn: () => apiClient.listToolCalls(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const executeMutation = useMutation({
    mutationFn: async () => {
      let parsed: Record<string, unknown>;
      try {
        parsed = argsJson.trim() ? (JSON.parse(argsJson) as Record<string, unknown>) : {};
      } catch {
        throw new Error("Arguments must be valid JSON");
      }
      return apiClient.executeTool(activeWorkspaceId!, activeTool!.name, {
        arguments: parsed,
        project_id: projectId || null,
      });
    },
    onSuccess: (res) => {
      setExecError(null);
      setLastResult(res);
      void queryClient.invalidateQueries({ queryKey: ["tool-calls", activeWorkspaceId] });
    },
    onError: (err) => {
      setExecError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to inspect and run investigation tools."
      />
    );
  }

  const tools = (toolsQuery.data ?? []).filter((t) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q);
  });

  const activeTool = tools.find((t) => t.name === selectedToolName) ?? tools[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold text-white">Tool Playground</h1>
            <span className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
              READ-ONLY SANDBOX DATA
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Discover and test typed investigation tools routed through ToolExecutionGateway.
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder="Search tools..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
        />
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                category === cat
                  ? "bg-emerald-600 text-white"
                  : "bg-slate-900 text-slate-400 hover:bg-slate-800"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {toolsQuery.isLoading ? (
        <LoadingState label="Loading tool catalog..." />
      ) : toolsQuery.isError ? (
        <ErrorState message={toolsQuery.error.message} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
            {tools.map((tool) => (
              <button
                key={tool.name}
                type="button"
                onClick={() => {
                  setSelectedToolName(tool.name);
                  setArgsJson("{}");
                  setExecError(null);
                }}
                className={`w-full text-left rounded-xl border p-3.5 transition-colors ${
                  activeTool?.name === tool.name
                    ? "border-emerald-500/50 bg-emerald-950/20"
                    : "border-slate-800 bg-slate-900 hover:bg-slate-800/70"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-white">{tool.name}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                    {tool.category}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-slate-400">{tool.description}</p>
              </button>
            ))}
          </div>

          <div className="lg:col-span-2 space-y-4">
            {activeTool ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="font-mono text-base font-semibold text-white">
                      {activeTool.name}{" "}
                      <span className="text-xs font-normal text-slate-400">
                        v{activeTool.version}
                      </span>
                    </h2>
                    <p className="mt-1 text-xs text-slate-400">{activeTool.description}</p>
                  </div>
                  <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-emerald-300">
                    {activeTool.risk_class}
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-[11px] font-medium text-slate-400">
                      Project Scope (optional)
                    </label>
                    <select
                      value={projectId}
                      onChange={(e) => setProjectId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    >
                      <option value="">Workspace-wide</option>
                      {(projectsQuery.data ?? []).map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-slate-400">Limits</div>
                    <div className="mt-1.5 text-xs text-slate-300">
                      Timeout: {activeTool.timeout_seconds}s | Max output:{" "}
                      {activeTool.max_output_bytes} B
                    </div>
                  </div>
                </div>

                <div>
                  <div className="text-[11px] font-medium text-slate-400">Input JSON Schema</div>
                  <pre className="mt-1 max-h-36 overflow-auto rounded-lg bg-slate-950 p-3 text-[11px] text-slate-300">
                    {JSON.stringify(activeTool.input_schema, null, 2)}
                  </pre>
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-slate-400">
                    Arguments (JSON)
                  </label>
                  <textarea
                    rows={3}
                    value={argsJson}
                    onChange={(e) => setArgsJson(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 font-mono text-xs text-white"
                  />
                </div>

                {execError && <ErrorState message={execError} />}

                <button
                  type="button"
                  disabled={!canExecute || executeMutation.isPending}
                  onClick={() => executeMutation.mutate()}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
                >
                  {executeMutation.isPending ? "Executing..." : "Execute Tool"}
                </button>

                {lastResult && (
                  <div className="space-y-3 border-t border-slate-800 pt-4">
                    <div className="flex flex-wrap items-center gap-3 text-xs">
                      <span className="font-semibold text-white">Status: {lastResult.status}</span>
                      <span className="text-slate-400">Duration: {lastResult.duration_ms} ms</span>
                      <span className="text-slate-400">Source: {lastResult.source}</span>
                      {lastResult.truncated && (
                        <span className="rounded bg-amber-500/20 px-2 py-0.5 text-amber-300">
                          TRUNCATED
                        </span>
                      )}
                    </div>

                    {lastResult.warnings.length > 0 && (
                      <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-2.5 text-xs text-amber-200">
                        {lastResult.warnings.join(" | ")}
                      </div>
                    )}

                    {lastResult.error && (
                      <ErrorState
                        message={`${lastResult.error.code}: ${lastResult.error.message}`}
                      />
                    )}

                    {lastResult.evidence.length > 0 && (
                      <div>
                        <div className="text-[11px] font-medium text-slate-400">
                          Evidence ({lastResult.evidence.length})
                        </div>
                        <div className="mt-1 flex flex-wrap gap-2">
                          {lastResult.evidence.map((ev) => (
                            <span
                              key={ev.evidence_id}
                              className="rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-emerald-300"
                            >
                              {ev.evidence_id} ({ev.completeness})
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    <div>
                      <div className="text-[11px] font-medium text-slate-400">
                        Structured Output (Safe Text)
                      </div>
                      <pre className="mt-1 max-h-72 overflow-auto rounded-lg bg-slate-950 p-3 text-[11px] text-slate-200">
                        {JSON.stringify(lastResult.data, null, 2)}
                      </pre>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <EmptyState
                title="No tools matched"
                description="Adjust category or search filter."
              />
            )}
          </div>
        </div>
      )}

      <section className="space-y-2">
        <h2 className="text-base font-medium text-white">Recent Tool Executions</h2>
        {(historyQuery.data?.length ?? 0) === 0 ? (
          <EmptyState
            title="No tool calls recorded yet"
            description="Execute a tool above to persist execution provenance."
          />
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Tool</th>
                  <th className="px-4 py-2.5">Source</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Duration</th>
                  <th className="px-4 py-2.5">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 text-slate-200">
                {historyQuery.data!.slice(0, 15).map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-2 font-mono">{item.tool_name}</td>
                    <td className="px-4 py-2">{item.execution_source}</td>
                    <td className="px-4 py-2">{item.status}</td>
                    <td className="px-4 py-2">{item.duration_ms} ms</td>
                    <td className="px-4 py-2 font-mono text-[11px]">
                      {item.evidence_refs.join(", ") || "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
