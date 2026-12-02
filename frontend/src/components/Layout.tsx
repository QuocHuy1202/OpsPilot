import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Brain,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FlaskConical,
  FolderKanban,
  GitBranch,
  Layers,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Moon,
  ScrollText,
  Search,
  Server,
  Settings,
  ShieldCheck,
  Sun,
  Wrench,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";
import { useTheme } from "../lib/theme-context";

const NAV_GROUPS = [
  {
    group: "OPERATIONS",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/assistant", label: "AI Assistant", icon: MessageSquare },
      { to: "/monitoring", label: "Monitoring", icon: Activity },
      { to: "/incidents", label: "Incidents", icon: AlertTriangle },
      { to: "/investigations", label: "Investigations", icon: Bot },
      { to: "/approvals", label: "Approvals", icon: ShieldCheck, badgeKey: "approvals" },
    ],
  },
  {
    group: "OBSERVABILITY",
    items: [
      { to: "/services", label: "Services", icon: Server },
      { to: "/logs", label: "Logs", icon: ScrollText },
      { to: "/metrics", label: "Metrics", icon: Activity },
      { to: "/traces", label: "Traces", icon: GitBranch },
    ],
  },
  {
    group: "INTELLIGENCE",
    items: [
      { to: "/agent-studio", label: "Agent Studio", icon: Cpu },
      { to: "/evaluation", label: "Evaluation", icon: FlaskConical },
      { to: "/memory", label: "Memory & Runbooks", icon: Brain },
      { to: "/analytics", label: "Analytics & Cost", icon: Layers },
    ],
  },
  {
    group: "DEVELOPMENT",
    items: [
      { to: "/sandbox", label: "Sandbox Lab", icon: FlaskConical },
      { to: "/tools", label: "Tools & MCP", icon: Wrench },
    ],
  },
  {
    group: "ADMINISTRATION",
    items: [
      { to: "/workspaces", label: "Workspaces", icon: Layers },
      { to: "/projects", label: "Projects", icon: FolderKanban },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const { user, activeWorkspaceId, setActiveWorkspaceId, logout } = useAuth();
  const queryClient = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  const activeWorkspace = user?.workspaces.find((w) => w.workspace_id === activeWorkspaceId);

  const overviewQuery = useQuery({
    queryKey: ["layout-overview-badge", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardOverview(activeWorkspaceId!, "7d"),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 30000,
  });

  const notificationsQuery = useQuery({
    queryKey: ["notifications", activeWorkspaceId],
    queryFn: () => apiClient.listNotifications(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 20000,
  });

  const markReadMut = useMutation({
    mutationFn: (id: string) => apiClient.markNotificationRead(activeWorkspaceId!, id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications", activeWorkspaceId] });
    },
  });

  const searchResultsQuery = useQuery({
    queryKey: ["global-search", activeWorkspaceId, searchQuery],
    queryFn: () => apiClient.searchDashboard(activeWorkspaceId!, searchQuery),
    enabled: Boolean(activeWorkspaceId) && searchQuery.trim().length >= 2,
  });

  const pendingApprovals = overviewQuery.data?.counts.pending_approvals ?? 0;

  const allItems = NAV_GROUPS.flatMap((g) => g.items);
  const currentCrumb =
    allItems.find((item) =>
      item.to === "/" ? location.pathname === "/" : location.pathname.startsWith(item.to),
    )?.label ?? "Dashboard";

  return (
    <div className="opspilot-shell min-h-screen flex bg-slate-950 text-slate-100">
      <aside
        className={`${
          collapsed ? "w-16" : "w-64"
        } border-r border-slate-800 bg-slate-900 flex flex-col transition-all duration-200 shrink-0`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-slate-800">
          {!collapsed && (
            <span className="font-semibold tracking-tight text-emerald-400">OpsPilot</span>
          )}
          <button
            type="button"
            aria-label="Toggle sidebar"
            onClick={() => setCollapsed((prev) => !prev)}
            className="p-1.5 rounded-md text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 p-2 space-y-4 overflow-y-auto">
          {NAV_GROUPS.map((group) => (
            <div key={group.group}>
              {!collapsed && (
                <div className="px-3 pb-1 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                  {group.group}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map(({ to, label, icon: Icon, badgeKey }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === "/"}
                    className={({ isActive }) =>
                      `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? "bg-emerald-500/15 text-emerald-400"
                          : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                      }`
                    }
                  >
                    <span className="flex items-center gap-3 min-w-0">
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{label}</span>}
                    </span>
                    {!collapsed && badgeKey === "approvals" && pendingApprovals > 0 && (
                      <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                        {pendingApprovals}
                      </span>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-800">
          <button
            type="button"
            onClick={logout}
            className="w-full flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-400 hover:bg-slate-800 hover:text-rose-300"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-800 bg-slate-900/60 px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-sm text-slate-400 shrink-0">
            <span>OpsPilot</span>
            <span>/</span>
            <span className="font-medium text-slate-100">{currentCrumb}</span>
          </div>

          <div className="relative flex-1 max-w-md">
            <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5">
              <Search className="h-4 w-4 text-slate-400 shrink-0" />
              <input
                type="search"
                aria-label="Global workspace search"
                value={searchQuery}
                onFocus={() => setSearchOpen(true)}
                onBlur={() => setTimeout(() => setSearchOpen(false), 180)}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSearchOpen(true);
                }}
                placeholder="Search incidents, investigations, memories, tools..."
                className="w-full bg-transparent text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none"
              />
            </div>

            {searchOpen && searchQuery.trim().length >= 2 && searchResultsQuery.data && (
              <div className="opspilot-card absolute left-0 right-0 top-11 z-50 rounded-xl border border-slate-700 bg-slate-900 p-3 shadow-xl space-y-2 max-h-80 overflow-y-auto text-xs">
                <div className="text-[11px] font-semibold text-slate-400">
                  Results for &ldquo;{searchResultsQuery.data.query}&rdquo;
                </div>
                {searchResultsQuery.data.incidents.map((inc) => (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => navigate("/incidents")}
                    className="w-full text-left rounded-md px-2 py-1.5 hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="truncate">{inc.title}</span>
                    <span className="text-[10px] text-amber-300 uppercase">{inc.severity}</span>
                  </button>
                ))}
                {searchResultsQuery.data.investigations.map((inv) => (
                  <button
                    key={inv.id}
                    type="button"
                    onClick={() => navigate("/investigations")}
                    className="w-full text-left rounded-md px-2 py-1.5 hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="truncate">Investigation: {inv.summary || inv.id}</span>
                    <span className="text-[10px] text-emerald-300">{inv.status}</span>
                  </button>
                ))}
                {searchResultsQuery.data.tools.map((tool) => (
                  <button
                    key={tool.name}
                    type="button"
                    onClick={() => navigate("/tools")}
                    className="w-full text-left rounded-md px-2 py-1.5 hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="font-mono text-sky-300">{tool.name}</span>
                    <span className="text-[10px] text-slate-400">{tool.category}</span>
                  </button>
                ))}
                {searchResultsQuery.data.incidents.length === 0 &&
                  searchResultsQuery.data.investigations.length === 0 &&
                  searchResultsQuery.data.tools.length === 0 &&
                  searchResultsQuery.data.memories.length === 0 && (
                    <div className="text-slate-500 py-1">No matching workspace records.</div>
                  )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 hover:bg-slate-700"
              >
                <Bell className="h-4 w-4" />
                {(notificationsQuery.data?.unread_count ?? 0) > 0 && (
                  <span className="absolute -right-1 -top-1 rounded-full bg-rose-500 px-1.5 text-[10px] font-bold text-white">
                    {notificationsQuery.data?.unread_count}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 top-11 z-50 w-80 rounded-xl border border-slate-700 bg-slate-900 p-3 shadow-xl space-y-2 max-h-80 overflow-y-auto text-xs">
                  <div className="font-semibold text-white">Notifications</div>
                  {(notificationsQuery.data?.items ?? []).length === 0 ? (
                    <div className="text-slate-400">No notifications yet.</div>
                  ) : (
                    (notificationsQuery.data?.items ?? []).slice(0, 10).map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-lg border p-2 ${
                          n.read_at
                            ? "border-slate-800 bg-slate-950/60 text-slate-400"
                            : "border-indigo-500/40 bg-indigo-500/10 text-slate-200"
                        }`}
                      >
                        <div className="font-medium">{n.title}</div>
                        <div className="text-[11px] opacity-80">{n.message}</div>
                        <div className="mt-1 flex items-center justify-between text-[10px]">
                          {n.deep_link && (
                            <button
                              type="button"
                              onClick={() => {
                                setNotifOpen(false);
                                navigate(n.deep_link!);
                              }}
                              className="text-indigo-400 hover:underline"
                            >
                              Open
                            </button>
                          )}
                          {!n.read_at && (
                            <button
                              type="button"
                              onClick={() => markReadMut.mutate(n.id)}
                              className="text-emerald-400 hover:underline"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
            <button
              type="button"
              aria-label="Toggle color theme"
              onClick={toggleTheme}
              className="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 hover:bg-slate-700"
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {user && user.workspaces.length > 0 && (
              <select
                aria-label="Active workspace"
                value={activeWorkspaceId ?? ""}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200"
              >
                {user.workspaces.map((ws) => (
                  <option key={ws.workspace_id} value={ws.workspace_id}>
                    {ws.workspace_name} ({ws.role})
                  </option>
                ))}
              </select>
            )}
            {user && (
              <div className="text-right hidden sm:block">
                <div className="text-xs font-medium text-slate-200">{user.email}</div>
                {activeWorkspace && (
                  <div className="text-[11px] text-emerald-400">Role: {activeWorkspace.role}</div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
