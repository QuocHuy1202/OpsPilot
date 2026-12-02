import {
  Activity,
  AlertTriangle,
  Bot,
  Brain,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  FolderGit2,
  Layers,
  LogOut,
  Settings,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth-context";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: Activity },
  { to: "/workspaces", label: "Workspaces", icon: Layers },
  { to: "/projects", label: "Projects", icon: FolderGit2 },
  { to: "/incidents", label: "Incidents", icon: AlertTriangle },
  { to: "/investigations", label: "Investigations", icon: Bot },
  { to: "/memory", label: "Memory", icon: Brain },
  { to: "/sandbox", label: "Sandbox Lab", icon: FlaskConical },
  { to: "/tools", label: "Tool Playground", icon: Wrench },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const { user, activeWorkspaceId, setActiveWorkspaceId, logout } = useAuth();
  const location = useLocation();

  const activeWorkspace = user?.workspaces.find((w) => w.workspace_id === activeWorkspaceId);
  const currentCrumb =
    NAV_ITEMS.find((item) => item.to === location.pathname)?.label ?? "Workspace";

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside
        className={`${
          collapsed ? "w-16" : "w-60"
        } shrink-0 border-r border-slate-800 bg-slate-900 flex flex-col transition-all duration-150`}
      >
        <div className="h-14 flex items-center justify-between px-4 border-b border-slate-800">
          {!collapsed && (
            <Link to="/" className="flex items-center gap-2 font-semibold text-white">
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
              <span>OpsPilot</span>
            </Link>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label="Toggle sidebar"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 p-2 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span>{label}</span>}
            </NavLink>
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
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <span>OpsPilot</span>
            <span>/</span>
            <span className="font-medium text-slate-100">{currentCrumb}</span>
          </div>

          <div className="flex items-center gap-4">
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
              <div className="text-right">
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
