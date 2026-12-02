import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { EvaluationPage } from "./EvaluationPage";

vi.mock("../lib/auth-context", () => ({
  useAuth: () => ({
    activeWorkspaceId: "ws-1",
    user: { id: "u-1", email: "approver@opspilot.local", full_name: "Approver", workspaces: [] },
  }),
}));

vi.mock("../lib/api-client", () => ({
  apiClient: {
    getEvaluationDatasets: vi.fn().mockResolvedValue({
      workspace_id: "ws-1",
      status: "NOT_RUN",
      metadata: null,
      families: {},
    }),
    listEvaluationRuns: vi.fn().mockResolvedValue([]),
    getEvaluationComparisons: vi.fn().mockResolvedValue({
      workspace_id: "ws-1",
      rows: [],
      real_llm_status: "BLOCKED",
      real_embeddings_status: "BLOCKED",
    }),
    getEvaluationRunCases: vi.fn().mockResolvedValue([]),
  },
}));

describe("EvaluationPage", () => {
  it("renders NOT_RUN empty state and honest REAL_LLM BLOCKED notice", async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <EvaluationPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Evaluation & Benchmarks")).toBeInTheDocument();
    expect(screen.getByText(/REAL_LLM Evaluation:/)).toBeInTheDocument();
    expect(screen.getByText(/No evaluation artifacts found yet/)).toBeInTheDocument();
  });
});
