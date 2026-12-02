import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  Check,
  ChevronDown,
  Copy,
  ExternalLink,
  MessageSquarePlus,
  Pencil,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { AssistantMarkdown } from "../components/ui/AssistantMarkdown";
import { FriendlyEmptyState, LoadingSkeleton } from "../components/ui/DataState";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient, type AssistantMessage } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function AssistantPage() {
  const { t, i18n } = useTranslation();
  const currentLang = i18n.language.startsWith("en") ? "en" : "vi";
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();

  const [selectedConvId, setSelectedConvId] = useState<string>("");
  const [searchTerm, setSearchTerm] = useState("");
  const [serviceName, setServiceName] = useState("orders-api-sandbox");
  const [externalProjectId, setExternalProjectId] = useState<string>("");
  const [runtimeMode, setRuntimeMode] = useState("antigravity_interactive");
  const [draft, setDraft] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [showTechRuntime, setShowTechRuntime] = useState(false);

  useEffect(() => {
    const qService = searchParams.get("service");
    const qPrompt = searchParams.get("prompt");
    if (qService) setServiceName(qService);
    if (qPrompt) setDraft(qPrompt);
  }, [searchParams]);

  const convsQuery = useQuery({
    queryKey: ["assistant-conversations", activeWorkspaceId],
    queryFn: () => apiClient.listConversations(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const runtimesQuery = useQuery({
    queryKey: ["runtimes-health", activeWorkspaceId],
    queryFn: () => apiClient.listRuntimes(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const extProjectsQuery = useQuery({
    queryKey: ["external-projects", activeWorkspaceId],
    queryFn: () => apiClient.listExternalProjects(activeWorkspaceId!),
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
        title: `${t("assistant.newChat")} (${serviceName})`,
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

  const updateConvMutation = useMutation({
    mutationFn: (vars: { id: string; title?: string; status?: "ACTIVE" | "ARCHIVED" }) =>
      apiClient.updateConversation(activeWorkspaceId!, vars.id, {
        title: vars.title,
        status: vars.status,
      }),
    onSuccess: () => {
      setRenamingId(null);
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
        external_project_id: externalProjectId || undefined,
        language: currentLang,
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

  const handleCopy = (id: string, text: string) => {
    void navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleSend = () => {
    if (!draft.trim() || !activeWorkspaceId || sendMutation.isPending) return;
    sendMutation.mutate(draft.trim());
  };

  const selectedRt = (runtimesQuery.data ?? []).find((r) => r.mode === runtimeMode);
  const friendlyRtLabel =
    runtimeMode === "deterministic_test"
      ? t("runtime.deterministic")
      : selectedRt?.status === "INTERACTIVE_READY"
        ? t("runtime.interactive")
        : selectedRt?.status === "READY" || selectedRt?.status === "AUTONOMOUS_READY"
          ? t("runtime.ready")
          : t("runtime.unavailable");

  const suggestedPrompts = [
    t("assistant.prompts.health"),
    t("assistant.prompts.investigate"),
    t("assistant.prompts.database"),
    t("assistant.prompts.deployments"),
    t("assistant.prompts.approvals"),
    t("assistant.prompts.memory"),
  ];

  const renderMessageBlocks = (msg: AssistantMessage) =>
    msg.content_blocks.map((block, idx) => (
      <div
        key={`${msg.id}-blk-${idx}`}
        className="mt-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs space-y-2"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium text-[var(--text-primary)]">{block.title}</span>
        </div>

        {block.block_type === "runtime_waiting" && typeof block.data.instruction === "string" && (
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 space-y-2">
            <div className="font-medium text-amber-500">{t("assistant.waitingBannerTitle")}</div>
            <p className="text-[var(--text-primary)] leading-relaxed">{block.data.instruction}</p>
            <button
              type="button"
              onClick={() => handleCopy(`${msg.id}-inst`, String(block.data.instruction))}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-500 hover:bg-amber-500/30"
            >
              <Copy className="h-3.5 w-3.5" />
              {copiedId === `${msg.id}-inst`
                ? t("assistant.copied")
                : t("assistant.copyInstruction")}
            </button>
          </div>
        )}

        {block.block_type === "investigation_progress" &&
          typeof block.data.investigation_id === "string" && (
            <div className="flex flex-wrap items-center gap-3">
              <StatusBadge status={String(block.data.status)} />
              <Link
                to="/investigations"
                className="inline-flex items-center gap-1 text-[var(--accent-primary)] hover:underline"
              >
                {t("assistant.openInvestigation")} <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          )}

        {block.block_type === "approval_request" && (
          <div className="flex items-center justify-between gap-2">
            <span className="text-amber-500 font-medium">
              {String(block.data.pending_count ?? 0)} {t("nav.approvals")}
            </span>
            <Link
              to="/approvals"
              className="inline-flex items-center gap-1 text-[var(--accent-primary)] hover:underline"
            >
              {t("assistant.openApprovals")} <ExternalLink className="h-3 w-3" />
            </Link>
          </div>
        )}

        {typeof block.data.summary === "string" && (
          <p className="text-[var(--text-secondary)] leading-relaxed">{block.data.summary}</p>
        )}
      </div>
    ));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-7.5rem)]">
      {/* Conversation Sidebar */}
      <aside className="opspilot-surface lg:col-span-3 rounded-2xl p-3 flex flex-col gap-3 min-h-[220px]">
        <button
          type="button"
          onClick={() => createConvMutation.mutate()}
          disabled={!activeWorkspaceId || createConvMutation.isPending}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-[var(--accent-primary)] px-3 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
        >
          <MessageSquarePlus className="h-4 w-4" />
          {t("assistant.newChat")}
        </button>

        <div className="opspilot-input flex items-center gap-2 rounded-lg px-2.5 py-1.5">
          <Search className="h-3.5 w-3.5 text-[var(--text-muted)] shrink-0" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder={t("assistant.searchChats")}
            className="w-full bg-transparent text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
          />
        </div>

        <div className="flex-1 overflow-y-auto space-y-1">
          {convsQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : conversations.length === 0 ? (
            <FriendlyEmptyState
              title={t("assistant.noChats")}
              description={t("assistant.subtitle")}
            />
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                onClick={() => setSelectedConvId(conv.id)}
                className={`group flex items-center justify-between rounded-xl px-3 py-2 text-xs cursor-pointer transition-colors ${
                  activeConv?.id === conv.id
                    ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                    : "hover:bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
                }`}
              >
                <div className="min-w-0 flex-1">
                  {renamingId === conv.id ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        updateConvMutation.mutate({ id: conv.id, title: renameValue });
                      }}
                      className="flex items-center gap-1"
                    >
                      <input
                        value={renameValue}
                        onChange={(e) => setRenameValue(e.target.value)}
                        onClick={(e) => e.stopPropagation()}
                        className="opspilot-input w-full rounded px-1.5 py-0.5 text-xs"
                        autoFocus
                      />
                      <button type="submit" aria-label="Save title" className="text-emerald-500">
                        <Check className="h-3.5 w-3.5" />
                      </button>
                    </form>
                  ) : (
                    <>
                      <div className="truncate font-medium text-[var(--text-primary)]">
                        {conv.title}
                      </div>
                      <div className="text-[11px] text-[var(--text-muted)] truncate">
                        {conv.service_name || "workspace"}
                      </div>
                    </>
                  )}
                </div>
                <div className="hidden group-hover:flex items-center gap-1 ml-1">
                  <button
                    type="button"
                    aria-label="Rename conversation"
                    onClick={(e) => {
                      e.stopPropagation();
                      setRenamingId(conv.id);
                      setRenameValue(conv.title);
                    }}
                    className="p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <Pencil className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    aria-label="Archive conversation"
                    onClick={(e) => {
                      e.stopPropagation();
                      updateConvMutation.mutate({ id: conv.id, status: "ARCHIVED" });
                    }}
                    className="p-1 text-[var(--text-muted)] hover:text-amber-500"
                  >
                    <Archive className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${conv.title}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteConvMutation.mutate(conv.id);
                    }}
                    className="p-1 text-[var(--text-muted)] hover:text-rose-500"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Chat Workspace */}
      <section className="opspilot-surface lg:col-span-9 rounded-2xl flex flex-col overflow-hidden">
        <header className="border-b border-[var(--border-subtle)] px-5 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-[var(--text-primary)] truncate">
              {activeConv?.title || t("assistant.title")}
            </h1>
            <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <span>{friendlyRtLabel}</span>
              <button
                type="button"
                onClick={() => setShowTechRuntime((v) => !v)}
                className="inline-flex items-center gap-0.5 text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <ChevronDown
                  className={`h-3 w-3 transition-transform ${showTechRuntime ? "rotate-180" : ""}`}
                />
                {t("runtime.diagnostics")}
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label={t("assistant.projectLabel")}
              value={externalProjectId}
              onChange={(e) => setExternalProjectId(e.target.value)}
              className="opspilot-input rounded-lg px-2.5 py-1.5"
            >
              <option value="">{t("assistant.sandboxDefault")}</option>
              {(extProjectsQuery.data ?? [])
                .filter((p) => p.status === "CONNECTED")
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
            </select>
            <select
              aria-label="Target service"
              value={serviceName}
              onChange={(e) => setServiceName(e.target.value)}
              className="opspilot-input rounded-lg px-2.5 py-1.5"
            >
              <option value="orders-api-sandbox">orders-api-sandbox</option>
              <option value="inventory-api-sandbox">inventory-api-sandbox</option>
              <option value="payments-api-sandbox">payments-api-sandbox</option>
            </select>
            <select
              aria-label="Execution runtime"
              value={runtimeMode}
              onChange={(e) => setRuntimeMode(e.target.value)}
              className="opspilot-input rounded-lg px-2.5 py-1.5"
            >
              <option value="deterministic_test">{t("runtime.deterministic")}</option>
              <option value="antigravity_interactive">{t("runtime.interactive")}</option>
              <option value="antigravity_delegated">Antigravity Delegated</option>
              <option value="codex_app_server">Codex App Server</option>
              <option value="litellm">LiteLLM</option>
            </select>
          </div>
        </header>

        {showTechRuntime && (
          <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-5 py-2.5 text-[11px] text-[var(--text-secondary)] flex flex-wrap gap-4">
            <span>mode: {runtimeMode}</span>
            <span>raw_status: {selectedRt?.status ?? "UNKNOWN"}</span>
            <span>autonomous_supported: {String(selectedRt?.autonomous_supported ?? false)}</span>
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-5 space-y-4" aria-live="polite">
          {(messagesQuery.data ?? []).length === 0 ? (
            <div className="mx-auto max-w-2xl py-8 text-center space-y-6">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                <Sparkles className="h-6 w-6" />
              </div>
              <div className="space-y-2">
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">
                  {t("assistant.welcomeTitle")}
                </h2>
                <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                  {t("assistant.welcomeBody")}
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                {suggestedPrompts.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => sendMutation.mutate(p)}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] transition-colors"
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
                  className={`max-w-2xl rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    msg.role === "user"
                      ? "bg-[var(--accent-primary)] text-white"
                      : "bg-[var(--bg-elevated)] border border-[var(--border-subtle)] text-[var(--text-primary)]"
                  }`}
                >
                  <AssistantMarkdown content={msg.content} />
                  {msg.role === "assistant" && renderMessageBlocks(msg)}
                  {msg.role === "assistant" && (
                    <div className="mt-2 flex items-center justify-between gap-2 pt-1.5 border-t border-[var(--border-subtle)]/50 text-[11px] text-[var(--text-muted)]">
                      <span>
                        {msg.evidence_refs.length > 0
                          ? `${t("assistant.evidenceTitle")}: ${msg.evidence_refs.length}`
                          : ""}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleCopy(msg.id, msg.content)}
                        className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                      >
                        <Copy className="h-3 w-3" />
                        {copiedId === msg.id ? t("assistant.copied") : t("assistant.copyResponse")}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {sendMutation.isPending && <LoadingSkeleton rows={2} />}
          {sendMutation.isError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              {t("states.errorTitle")}
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="border-t border-[var(--border-subtle)] p-3.5 flex items-end gap-2 bg-[var(--bg-surface)]"
        >
          <textarea
            rows={2}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder={t("assistant.composerPlaceholder")}
            className="opspilot-input flex-1 resize-none rounded-xl px-3.5 py-2.5 text-sm"
          />
          <button
            type="submit"
            disabled={!draft.trim() || sendMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent-primary)] px-4 py-2.5 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {t("assistant.send")}
          </button>
        </form>
      </section>
    </div>
  );
}
