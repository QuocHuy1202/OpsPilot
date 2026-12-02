import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CheckCircle2,
  Copy,
  ExternalLink,
  MessageSquarePlus,
  Search,
  Send,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, LoadingState } from "../components/StateViews";
import { apiClient, type AssistantMessage } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

const SUGGESTED_PROMPTS = [
  "Check health of orders-api-sandbox",
  "Investigate why orders-api-sandbox is slow",
  "Check the database slow queries for orders-api-sandbox",
  "Show pending approval status",
  "Search operational memory for past incidents",
];

export function AssistantPage() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [selectedConvId, setSelectedConvId] = useState<string>("");
  const [searchTerm, setSearchTerm] = useState("");
  const [serviceName, setServiceName] = useState("orders-api-sandbox");
  const [runtimeMode, setRuntimeMode] = useState("deterministic_test");
  const [draft, setDraft] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const convsQuery = useQuery({
    queryKey: ["assistant-conversations", activeWorkspaceId],
    queryFn: () => apiClient.listConversations(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const conversations = (convsQuery.data ?? []).filter((c) =>
    c.title.toLowerCase().includes(searchTerm.toLowerCase()),
  );
  const activeConv = conversations.find((c) => c.id === selectedConvId) ?? conversations[0] ?? null;

  const messagesQuery = useQuery({
    queryKey: ["assistant-messages", activeWorkspaceId, activeConv?.id],
    queryFn: () => apiClient.listMessages(activeWorkspaceId!, activeConv!.id),
    enabled: Boolean(activeWorkspaceId && activeConv?.id),
  });

  const createConvMutation = useMutation({
    mutationFn: () =>
      apiClient.createConversation(activeWorkspaceId!, {
        title: `Operations Chat (${serviceName})`,
        service_name: serviceName,
        preferred_runtime: runtimeMode,
      }),
    onSuccess: (conv) => {
      setSelectedConvId(conv.id);
      void queryClient.invalidateQueries({
        queryKey: ["assistant-conversations", activeWorkspaceId],
      });
    },
  });

  const deleteConvMutation = useMutation({
    mutationFn: (convId: string) => apiClient.deleteConversation(activeWorkspaceId!, convId),
    onSuccess: () => {
      setSelectedConvId("");
      void queryClient.invalidateQueries({
        queryKey: ["assistant-conversations", activeWorkspaceId],
      });
    },
  });

  const sendMutation = useMutation({
    mutationFn: async (text: string) => {
      let convId = activeConv?.id;
      if (!convId) {
        const created = await apiClient.createConversation(activeWorkspaceId!, {
          title: text.slice(0, 48),
          service_name: serviceName,
          preferred_runtime: runtimeMode,
        });
        convId = created.id;
        setSelectedConvId(convId);
      }
      return apiClient.sendAssistantMessage(activeWorkspaceId!, convId, {
        content: text,
        idempotency_key: `ui-${Date.now()}`,
        service_name: serviceName,
        execution_mode: runtimeMode,
      });
    },
    onSuccess: () => {
      setDraft("");
      void queryClient.invalidateQueries({
        queryKey: ["assistant-conversations", activeWorkspaceId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["assistant-messages", activeWorkspaceId],
      });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft.trim() || !activeWorkspaceId || sendMutation.isPending) return;
    sendMutation.mutate(draft.trim());
  };

  const renderMessageBlocks = (msg: AssistantMessage) =>
    msg.content_blocks.map((block, idx) => (
      <div
        key={`${msg.id}-blk-${idx}`}
        className="mt-2 rounded-lg border border-slate-700/70 bg-slate-950/80 p-3 text-xs space-y-1.5"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium text-indigo-300">{block.title || block.block_type}</span>
          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
            {block.block_type}
          </span>
        </div>
        {block.block_type === "runtime_waiting" && typeof block.data.instruction === "string" && (
          <div className="space-y-2">
            <p className="text-amber-200">{block.data.instruction}</p>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(String(block.data.instruction));
                setCopiedId(msg.id);
              }}
              className="inline-flex items-center gap-1.5 rounded bg-amber-500/20 px-2.5 py-1 text-[11px] font-medium text-amber-200 hover:bg-amber-500/30"
            >
              <Copy className="h-3 w-3" />
              {copiedId === msg.id ? "Copied MCP Instruction" : "Copy Antigravity Instruction"}
            </button>
          </div>
        )}
        {block.block_type === "investigation_progress" &&
          typeof block.data.investigation_id === "string" && (
            <div className="flex flex-wrap items-center gap-3 text-slate-300">
              <span>Status: {String(block.data.status)}</span>
              <Link
                to="/investigations"
                className="inline-flex items-center gap-1 text-indigo-400 hover:text-indigo-300"
              >
                Open Investigations <ExternalLink className="h-3 w-3" />
              </Link>
              <Link
                to="/agent-studio"
                className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300"
              >
                Agent Studio <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          )}
        {block.block_type === "approval_request" && (
          <div className="flex items-center justify-between text-amber-300">
            <span>
              Pending approvals: {String(block.data.pending_count ?? 0)} (Explicit human approval
              required)
            </span>
            <Link
              to="/approvals"
              className="inline-flex items-center gap-1 text-indigo-400 hover:text-indigo-300"
            >
              Review Approvals <ExternalLink className="h-3 w-3" />
            </Link>
          </div>
        )}
        {typeof block.data.summary === "string" && (
          <p className="text-slate-300">{block.data.summary}</p>
        )}
      </div>
    ));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-8rem)]">
      {/* Sidebar */}
      <aside className="lg:col-span-3 rounded-xl border border-slate-800 bg-slate-900 p-3 flex flex-col gap-3">
        <button
          type="button"
          onClick={() => createConvMutation.mutate()}
          disabled={!activeWorkspaceId || createConvMutation.isPending}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Conversation
        </button>

        <div className="relative">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500"
          />
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5">
          {convsQuery.isLoading ? (
            <LoadingState label="Loading conversations..." />
          ) : conversations.length === 0 ? (
            <EmptyState
              title="No conversations"
              description="Start a chat to query health, logs, or run Multi-Agent investigations."
            />
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-lg border px-2.5 py-2 text-xs cursor-pointer ${
                  activeConv?.id === conv.id
                    ? "border-indigo-500/60 bg-indigo-500/10 text-white"
                    : "border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700"
                }`}
                onClick={() => setSelectedConvId(conv.id)}
              >
                <div className="min-w-0">
                  <div className="truncate font-medium">{conv.title}</div>
                  <div className="text-[11px] text-slate-400 truncate">
                    {conv.service_name || "all services"} · {conv.preferred_runtime}
                  </div>
                </div>
                <button
                  type="button"
                  aria-label={`Delete ${conv.title}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    deleteConvMutation.mutate(conv.id);
                  }}
                  className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-rose-400 p-1"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat */}
      <section className="lg:col-span-9 rounded-xl border border-slate-800 bg-slate-900 flex flex-col overflow-hidden">
        <header className="border-b border-slate-800 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-indigo-400" />
            <div>
              <h1 className="text-sm font-semibold text-white">
                {activeConv?.title || "OpsPilot AI Assistant"}
              </h1>
              <p className="text-[11px] text-slate-400">
                Natural-language operations over LangGraph, 20 read-only tools &amp; Antigravity MCP
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label="Target service"
              value={serviceName}
              onChange={(e) => setServiceName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-200"
            >
              <option value="orders-api-sandbox">orders-api-sandbox</option>
              <option value="inventory-api-sandbox">inventory-api-sandbox</option>
              <option value="payments-api-sandbox">payments-api-sandbox</option>
            </select>
            <select
              aria-label="Execution runtime"
              value={runtimeMode}
              onChange={(e) => setRuntimeMode(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-200"
            >
              <option value="deterministic_test">deterministic_test</option>
              <option value="antigravity_interactive">antigravity_interactive (MCP)</option>
              <option value="antigravity_delegated">antigravity_delegated</option>
              <option value="codex_app_server">codex_app_server</option>
              <option value="litellm">litellm</option>
            </select>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto p-4 space-y-3" aria-live="polite">
          {(messagesQuery.data ?? []).length === 0 ? (
            <div className="space-y-4 py-6">
              <div className="text-center space-y-1">
                <p className="text-sm font-medium text-white">
                  Ask OpsPilot anything about your services
                </p>
                <p className="text-xs text-slate-400">
                  Read-only diagnostics run immediately; investigations reuse LangGraph &amp;
                  require human approval before any mutation.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2">
                {SUGGESTED_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => sendMutation.mutate(p)}
                    className="rounded-full border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-300 hover:border-indigo-500 hover:text-white"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            (messagesQuery.data ?? []).map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-2xl rounded-xl px-4 py-3 text-xs ${
                    msg.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "border border-slate-800 bg-slate-950 text-slate-200"
                  }`}
                >
                  <div className="whitespace-pre-wrap">{msg.content}</div>
                  {msg.role === "assistant" && renderMessageBlocks(msg)}
                  {msg.evidence_refs.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {msg.evidence_refs.map((ev, i) => (
                        <span
                          key={`${msg.id}-ev-${i}`}
                          className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          {String(ev.source)}: {String(ev.evidence_id)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {sendMutation.isPending && <LoadingState label="Running assistant workflow..." />}
          {sendMutation.isError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4" />
              Failed to process message. Please check authentication and workspace permissions.
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="border-t border-slate-800 p-3 flex gap-2">
          <input
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Ask OpsPilot to check health, query slow SQL, or investigate an incident..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <button
            type="submit"
            disabled={!draft.trim() || sendMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Send
          </button>
        </form>
      </section>
    </div>
  );
}
