import { useQuery } from "@tanstack/react-query";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";

export function SettingsPage() {
  const settingsQuery = useQuery({
    queryKey: ["policy-settings"],
    queryFn: apiClient.getPolicySettings,
  });

  if (settingsQuery.isLoading) {
    return <LoadingState label="Loading policy settings..." />;
  }
  if (settingsQuery.isError) {
    return <ErrorState message={settingsQuery.error.message} />;
  }

  const s = settingsQuery.data!;
  const rows = [
    { label: "Environment", value: s.app_env },
    { label: "ALLOW_SELF_APPROVAL", value: String(s.allow_self_approval) },
    { label: "REQUIRE_APPROVAL_FOR_MUTATIONS", value: String(s.require_approval_for_mutations) },
    { label: "ALLOW_PRODUCTION_MUTATIONS", value: String(s.allow_production_mutations) },
    { label: "LLM Provider", value: s.llm_provider },
    { label: "LLM Model (Dev)", value: s.llm_model || "(not configured)" },
    { label: "LLM Model (Eval)", value: s.eval_llm_model || "(not configured)" },
    { label: "LLM Credentials Configured", value: s.llm_configured ? "Yes" : "No (safe fallback)" },
    { label: "Max Tool Calls / Iterations", value: `${s.max_tool_calls} / ${s.max_iterations}` },
    {
      label: "Run Token / Cost Budget",
      value: `${s.max_run_tokens} tokens / $${s.max_run_cost_usd}`,
    },
    { label: "Langfuse Profile Enabled", value: String(s.langfuse_enabled) },
  ];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-white">Security Policy & Runtime Settings</h1>
      <div className="rounded-xl border border-slate-800 bg-slate-900 divide-y divide-slate-800">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center justify-between px-5 py-3 text-sm">
            <span className="text-slate-400">{row.label}</span>
            <span className="font-mono text-xs text-slate-200">{row.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
