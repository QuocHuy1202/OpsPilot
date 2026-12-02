import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Brain,
  CalendarClock,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FileBarChart,
  FlaskConical,
  FolderKanban,
  GitBranch,
  HelpCircle,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  ScrollText,
  Search,
  Server,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  Wrench,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { setAppLanguage } from "../i18n";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";
import { useTheme } from "../lib/theme-context";
import { OnboardingModal } from "./ui/OnboardingModal";

export function Layout() {
  const { t, i18n } = useTranslation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(() => {
    try {
      return window.localStorage.getItem("opspilot.onboarded") !== "1";
    } catch {
      return false;
    }
  });

  const { user, activeWorkspaceId, setActiveWorkspaceId, logout } = useAuth();
  const queryClient = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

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
  const currentLang = i18n.language.startsWith("en") ? "en" : "vi";

  const mainNav = [
    { to: "/", label: t("nav.assistant"), icon: MessageSquare },
    { to: "/overview", label: t("nav.overview"), icon: LayoutDashboard },
    { to: "/services", label: t("nav.services"), icon: Server },
    { to: "/monitoring", label: t("nav.monitoring"), icon: Activity },
    { to: "/incidents", label: t("nav.incidents"), icon: AlertTriangle },
    { to: "/approvals", label: t("nav.approvals"), icon: ShieldCheck, badge: pendingApprovals },
    { to: "/scheduled-tasks", label: t("nav.scheduledTasks"), icon: CalendarClock },
    { to: "/reports", label: t("nav.reports"), icon: FileBarChart },
  ];

  const advancedNav = [
    { to: "/investigations", label: t("nav.investigations"), icon: Bot },
    { to: "/agent-studio", label: t("nav.agentStudio"), icon: Cpu },
    { to: "/memory", label: t("nav.memory"), icon: Brain },
    { to: "/tools", label: t("nav.tools"), icon: Wrench },
    { to: "/sandbox", label: t("nav.sandbox"), icon: FlaskConical },
    { to: "/evaluation", label: t("nav.evaluation"), icon: Layers },
    { to: "/logs", label: `${t("nav.observability")} (Logs)`, icon: ScrollText },
    { to: "/traces", label: `${t("nav.observability")} (Traces)`, icon: GitBranch },
  ];

  const systemNav = [
    { to: "/workspaces", label: t("nav.workspaces"), icon: Layers },
    { to: "/projects", label: t("nav.projects"), icon: FolderKanban },
    { to: "/settings", label: t("nav.settings"), icon: Settings },
    { to: "/help", label: t("nav.help"), icon: HelpCircle },
  ];

  const allItems = [...mainNav, ...advancedNav, ...systemNav];
  const currentCrumb =
    allItems.find((it) =>
      it.to === "/" ? location.pathname === "/" : location.pathname.startsWith(it.to),
    )?.label ?? t("nav.assistant");

  const closeOnboarding = () => {
    setOnboardingOpen(false);
    try {
      window.localStorage.setItem("opspilot.onboarded", "1");
    } catch {
      // Ignore storage errors
    }
  };

  const renderNavLink = (item: {
    to: string;
    label: string;
    icon: typeof MessageSquare;
    badge?: number;
  }) => {
    const Icon = item.icon;
    return (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.to === "/"}
        className={({ isActive }) =>
          `flex items-center justify-between gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
            isActive
              ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]"
              : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          }`
        }
      >
        <span className="flex items-center gap-2.5 min-w-0">
          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
          {!collapsed && <span className="truncate">{item.label}</span>}
        </span>
        {!collapsed && item.badge && item.badge > 0 ? (
          <span className="rounded-full bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-500">
            {item.badge}
          </span>
        ) : null}
      </NavLink>
    );
  };

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3.5">
        <NavLink to="/" className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-primary)] text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-sm font-semibold text-[var(--text-primary)] truncate">
                {t("app.name")}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] truncate">
                {t("app.tagline")}
              </div>
            </div>
          )}
        </NavLink>
        <button
          type="button"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          onClick={() => setCollapsed((v) => !v)}
          className="hidden lg:inline-flex rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4" aria-label="Main navigation">
        <div className="space-y-0.5">
          {!collapsed && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              {t("nav.mainWorkspace")}
            </div>
          )}
          {mainNav.map(renderNavLink)}
        </div>

        <div className="space-y-0.5">
          <button
            type="button"
            onClick={() => setAdvancedOpen((v) => !v)}
            aria-expanded={advancedOpen}
            className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)] hover:bg-[var(--bg-elevated)]"
          >
            <span>{collapsed ? "+" : t("nav.advanced")}</span>
            {!collapsed && (
              <ChevronDown
                className={`h-3.5 w-3.5 transition-transform ${advancedOpen ? "rotate-180" : ""}`}
              />
            )}
          </button>
          {(advancedOpen || collapsed) && (
            <div className="space-y-0.5">{advancedNav.map(renderNavLink)}</div>
          )}
        </div>

        <div className="space-y-0.5">
          {!collapsed && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              {t("nav.system")}
            </div>
          )}
          {systemNav.map(renderNavLink)}
        </div>
      </nav>

      <div className="border-t border-[var(--border-subtle)] p-2.5">
        <button
          type="button"
          onClick={() => logout()}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-rose-400"
        >
          <LogOut className="h-4 w-4 shrink-0" />
          {!collapsed && <span>{t("topbar.signOut")}</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="opspilot-shell min-h-screen flex bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:flex flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all duration-150 ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileNavOpen(false)} />
          <aside className="relative z-10 w-64 bg-[var(--bg-surface)] border-r border-[var(--border-subtle)] h-full">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileNavOpen(false)}
              className="absolute right-2 top-3 rounded-lg p-1.5 text-[var(--text-secondary)]"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden rounded-lg border border-[var(--border-subtle)] p-1.5 text-[var(--text-secondary)]"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-xs text-[var(--text-muted)] truncate">
              <span className="hidden sm:inline">{t("app.name")}</span>
              <span className="hidden sm:inline">/</span>
              <span className="font-medium text-sm text-[var(--text-primary)] truncate">
                {currentCrumb}
              </span>
            </div>
          </div>

          <div className="relative flex-1 max-w-md hidden md:block">
            <div className="opspilot-input flex items-center gap-2 rounded-lg px-3 py-1.5">
              <Search className="h-3.5 w-3.5 text-[var(--text-muted)] shrink-0" />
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
                placeholder={t("topbar.searchPlaceholder")}
                className="w-full bg-transparent text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
              />
            </div>

            {searchOpen && searchQuery.trim().length >= 2 && searchResultsQuery.data && (
              <div className="opspilot-surface absolute left-0 right-0 top-10 z-50 rounded-xl p-3 space-y-1.5 max-h-80 overflow-y-auto text-xs">
                {searchResultsQuery.data.incidents.map((inc) => (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => navigate("/incidents")}
                    className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-[var(--bg-elevated)] flex items-center justify-between"
                  >
                    <span className="truncate">{inc.title}</span>
                    <span className="text-[10px] text-amber-500 uppercase">{inc.severity}</span>
                  </button>
                ))}
                {searchResultsQuery.data.investigations.map((inv) => (
                  <button
                    key={inv.id}
                    type="button"
                    onClick={() => navigate("/investigations")}
                    className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-[var(--bg-elevated)] flex items-center justify-between"
                  >
                    <span className="truncate">{inv.summary || inv.id}</span>
                    <span className="text-[10px] text-blue-500">{inv.status}</span>
                  </button>
                ))}
                {searchResultsQuery.data.incidents.length === 0 &&
                  searchResultsQuery.data.investigations.length === 0 && (
                    <div className="text-[var(--text-muted)] py-1">{t("states.emptyTitle")}</div>
                  )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Language Switcher */}
            <div
              className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-[11px]"
              role="group"
              aria-label={t("topbar.language")}
            >
              <button
                type="button"
                onClick={() => setAppLanguage("vi")}
                className={`rounded-md px-2 py-1 font-medium transition-colors ${
                  currentLang === "vi"
                    ? "bg-[var(--accent-primary)] text-white"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                VI
              </button>
              <button
                type="button"
                onClick={() => setAppLanguage("en")}
                className={`rounded-md px-2 py-1 font-medium transition-colors ${
                  currentLang === "en"
                    ? "bg-[var(--accent-primary)] text-white"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                EN
              </button>
            </div>

            {/* Notifications */}
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <Bell className="h-4 w-4" />
                {(notificationsQuery.data?.unread_count ?? 0) > 0 && (
                  <span className="absolute -right-1 -top-1 rounded-full bg-rose-500 px-1.5 text-[10px] font-bold text-white">
                    {notificationsQuery.data?.unread_count}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="opspilot-surface absolute right-0 top-11 z-50 w-80 rounded-xl p-3 space-y-2 max-h-80 overflow-y-auto text-xs">
                  <div className="font-semibold text-[var(--text-primary)]">
                    {t("topbar.notifications")}
                  </div>
                  {(notificationsQuery.data?.items ?? []).length === 0 ? (
                    <div className="text-[var(--text-muted)]">{t("topbar.noNotifications")}</div>
                  ) : (
                    (notificationsQuery.data?.items ?? []).slice(0, 10).map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-lg border p-2.5 ${
                          n.read_at
                            ? "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-muted)]"
                            : "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--text-primary)]"
                        }`}
                      >
                        <div className="font-medium">{n.title}</div>
                        <div className="text-[11px] opacity-85 mt-0.5">{n.message}</div>
                        <div className="mt-1.5 flex items-center justify-between text-[11px]">
                          {n.deep_link && (
                            <button
                              type="button"
                              onClick={() => {
                                setNotifOpen(false);
                                navigate(n.deep_link!);
                              }}
                              className="text-[var(--accent-primary)] hover:underline"
                            >
                              {t("topbar.open")}
                            </button>
                          )}
                          {!n.read_at && (
                            <button
                              type="button"
                              onClick={() => markReadMut.mutate(n.id)}
                              className="text-emerald-500 hover:underline"
                            >
                              {t("topbar.markRead")}
                            </button>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>

            {/* Theme Toggle */}
            <button
              type="button"
              aria-label="Toggle color theme"
              onClick={toggleTheme}
              title={theme === "dark" ? t("topbar.themeLight") : t("topbar.themeDark")}
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {/* Workspace Selector */}
            {user && user.workspaces.length > 0 && (
              <select
                aria-label="Active workspace"
                value={activeWorkspaceId ?? ""}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                className="opspilot-input hidden sm:block rounded-lg px-2.5 py-1.5 text-xs max-w-[170px]"
              >
                {user.workspaces.map((ws) => (
                  <option key={ws.workspace_id} value={ws.workspace_id}>
                    {ws.workspace_name} ({ws.role})
                  </option>
                ))}
              </select>
            )}

            {user && (
              <div className="hidden xl:block text-right">
                <div className="text-xs font-medium text-[var(--text-primary)]">{user.email}</div>
                {activeWorkspace && (
                  <div className="text-[11px] text-[var(--text-muted)]">{activeWorkspace.role}</div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>

      <OnboardingModal open={onboardingOpen} onClose={closeOnboarding} />
    </div>
  );
}
