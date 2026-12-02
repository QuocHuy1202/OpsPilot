import { env } from "./env";

export interface ApiErrorPayload {
  code: string;
  message: string;
  request_id?: string;
}

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId?: string;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.status = status;
    this.code = payload.code;
    this.requestId = payload.request_id;
  }
}

export interface WorkspaceRoleSummary {
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
  role: string;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  workspaces: WorkspaceRoleSummary[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: UserProfile;
}

export interface Workspace {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  role: string;
  created_at: string;
}

export interface Project {
  id: string;
  workspace_id: string;
  owner_id: string;
  name: string;
  description: string;
  created_at: string;
}

export interface Incident {
  id: string;
  workspace_id: string;
  project_id: string;
  service_id: string | null;
  fingerprint: string;
  severity: "low" | "medium" | "high" | "critical";
  status: string;
  title: string;
  description: string;
  opened_at: string;
  closed_at: string | null;
}

export interface DashboardSummary {
  workspace_id: string;
  project_count: number;
  service_count: number;
  open_incident_count: number;
  total_incident_count: number;
  agent_run_count: number;
}

export interface PolicySettings {
  app_env: string;
  allow_self_approval: boolean;
  require_approval_for_mutations: boolean;
  allow_production_mutations: boolean;
  llm_provider: string;
  llm_model: string;
  eval_llm_model: string;
  llm_configured: boolean;
  max_tool_calls: number;
  max_iterations: number;
  investigation_timeout_seconds: number;
  max_run_tokens: number;
  max_run_cost_usd: number;
  langfuse_enabled: boolean;
}

const TOKEN_STORAGE_KEY = "opspilot_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${env.apiBaseUrl}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let payload: ApiErrorPayload = {
      code: "HTTP_ERROR",
      message: `Request failed with status ${response.status}`,
    };
    try {
      const parsed = (await response.json()) as Partial<ApiErrorPayload>;
      if (parsed.code && parsed.message) {
        payload = {
          code: parsed.code,
          message: parsed.message,
          request_id: parsed.request_id,
        };
      }
    } catch {
      // Fallback to generic payload
    }
    throw new ApiClientError(response.status, payload);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<UserProfile>("/api/v1/auth/me"),
  listWorkspaces: () => request<Workspace[]>("/api/v1/workspaces"),
  getWorkspaceSummary: (workspaceId: string) =>
    request<DashboardSummary>(`/api/v1/workspaces/${workspaceId}/summary`),
  listProjects: (workspaceId: string) =>
    request<Project[]>(`/api/v1/workspaces/${workspaceId}/projects`),
  createProject: (workspaceId: string, payload: { name: string; description: string }) =>
    request<Project>(`/api/v1/workspaces/${workspaceId}/projects`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listIncidents: (workspaceId: string) =>
    request<Incident[]>(`/api/v1/workspaces/${workspaceId}/incidents`),
  createIncident: (
    workspaceId: string,
    payload: {
      project_id: string;
      severity: "low" | "medium" | "high" | "critical";
      title: string;
      description: string;
    },
  ) =>
    request<Incident>(`/api/v1/workspaces/${workspaceId}/incidents`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPolicySettings: () => request<PolicySettings>("/api/v1/settings/policy"),
};
