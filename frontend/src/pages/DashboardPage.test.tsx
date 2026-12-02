import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ThemeProvider, useTheme } from "../lib/theme-context";
import { DashboardPage } from "./DashboardPage";

vi.mock("../lib/auth-context", () => ({
  useAuth: () => ({
    activeWorkspaceId: "ws-1",
    user: { id: "u-1", email: "ops@opspilot.local", full_name: "Ops", workspaces: [] },
  }),
}));

vi.mock("../lib/api-client", () => ({
  apiClient: {
    getDashboardOverview: vi.fn().mockResolvedValue({
      workspace_id: "ws-1",
      window: "7d",
      generated_at: "2026-12-02T00:00:00Z",
      counts: {
        total_incidents: 5,
        open_incidents: 1,
        active_investigations: 1,
        completed_investigations: 4,
        pending_approvals: 2,
        agent_remediated_recoveries: 3,
        human_remediated_recoveries: 0,
        external_or_cleanup_recoveries: 1,
        blocked_remediations: 1,
        total_memories: 6,
        verified_memories: 4,
      },
      incident_severity_breakdown: { high: 3, critical: 2 },
      investigation_status_breakdown: { COMPLETED: 4, RUNNING: 1 },
      recovery_attribution_breakdown: { AGENT_REMEDIATED: 3, EVALUATOR_CLEANUP: 1 },
      recent_incidents: [],
      recent_investigations: [],
      limitations: [
        "LLM_API_KEY is not configured; live investigations default to deterministic_test mode.",
      ],
    }),
  },
}));

function ThemeProbe() {
  const { theme, toggleTheme } = useTheme();
  return (
    <button type="button" onClick={toggleTheme}>
      theme:{theme}
    </button>
  );
}

describe("Phase 8 Dashboard & Theme", () => {
  it("renders Operations Overview separating agent-remediated from blocked/cleanup", async () => {
    const qc = new QueryClient();
    render(
      <ThemeProvider>
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>,
    );

    expect(await screen.findByText(/Tổng quan hệ thống|System Overview/i)).toBeInTheDocument();
    expect(screen.getByText(/Agent-remediated: 3/i)).toBeInTheDocument();
    expect(screen.getByText(/1 blocked \/ 1 external/i)).toBeInTheDocument();
  });

  it("toggles dark and light theme", () => {
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    const btn = screen.getByRole("button");
    expect(btn).toHaveTextContent("theme:dark");
    fireEvent.click(btn);
    expect(btn).toHaveTextContent("theme:light");
    expect(document.documentElement.classList.contains("theme-light")).toBe(true);
  });
});
