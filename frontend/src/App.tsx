import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { LoadingState } from "./components/StateViews";
import { AuthProvider, useAuth } from "./lib/auth-context";
import { ThemeProvider } from "./lib/theme-context";
import { AgentStudioPage } from "./pages/AgentStudioPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { AssistantPage } from "./pages/AssistantPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { HelpPage } from "./pages/HelpPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { InvestigationsPage } from "./pages/InvestigationsPage";
import { LoginPage } from "./pages/LoginPage";
import { MemoryPage } from "./pages/MemoryPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { ObservabilityPage } from "./pages/ObservabilityPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SandboxLabPage } from "./pages/SandboxLabPage";
import { ScheduledTasksPage } from "./pages/ScheduledTasksPage";
import { ServicesPage } from "./pages/ServicesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ToolPlaygroundPage } from "./pages/ToolPlaygroundPage";
import { WorkspacesPage } from "./pages/WorkspacesPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoutes() {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)] flex items-center justify-center">
        <LoadingState label="Restoring session..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <Layout />;
}

export default function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <BrowserRouter>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route element={<ProtectedRoutes />}>
                  <Route path="/" element={<AssistantPage />} />
                  <Route path="/assistant" element={<AssistantPage />} />
                  <Route path="/overview" element={<DashboardPage />} />
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/services" element={<ServicesPage />} />
                  <Route path="/monitoring" element={<MonitoringPage />} />
                  <Route path="/incidents" element={<IncidentsPage />} />
                  <Route path="/investigations" element={<InvestigationsPage />} />
                  <Route path="/approvals" element={<ApprovalsPage />} />
                  <Route path="/scheduled-tasks" element={<ScheduledTasksPage />} />
                  <Route path="/reports" element={<ReportsPage />} />
                  <Route path="/logs" element={<ObservabilityPage mode="logs" />} />
                  <Route path="/metrics" element={<ObservabilityPage mode="metrics" />} />
                  <Route path="/traces" element={<ObservabilityPage mode="traces" />} />
                  <Route path="/agent-studio" element={<AgentStudioPage />} />
                  <Route path="/evaluation" element={<EvaluationPage />} />
                  <Route path="/memory" element={<MemoryPage />} />
                  <Route path="/analytics" element={<AnalyticsPage />} />
                  <Route path="/sandbox" element={<SandboxLabPage />} />
                  <Route path="/tools" element={<ToolPlaygroundPage />} />
                  <Route path="/workspaces" element={<WorkspacesPage />} />
                  <Route path="/projects" element={<ProjectsPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                  <Route path="/help" element={<HelpPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </BrowserRouter>
          </AuthProvider>
        </QueryClientProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}
