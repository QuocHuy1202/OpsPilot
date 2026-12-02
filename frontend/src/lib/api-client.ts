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

export interface SandboxScenario {
  scenario_id: string;
  name: string;
  description: string;
  affected_service: string;
  fault_category: string;
  expected_symptoms: string[];
  max_duration_seconds: number;
  default_load_target: string;
}

export interface SandboxStatus {
  lifecycle: string;
  active_scenario_id: string | null;
  activated_at: string | null;
  expires_at: string | null;
  last_error: string | null;
  orders_api_health: string;
  inventory_service_health: string;
}

export interface SandboxApproval {
  id: string;
  workspace_id: string;
  scenario_id: string;
  plan_hash: string;
  requested_by: string;
  approved_by: string | null;
  status: string;
  expires_at: string;
}

export interface LoadTestRun {
  run_id: string;
  target: string;
  status: string;
  concurrency: number;
  rps: number;
  duration_seconds: number;
  started_at: string;
  ended_at: string | null;
  total_requests: number;
  successful_requests: number;
  failed_requests: number;
  timeout_count: number;
  status_codes: Record<string, number>;
  avg_latency_ms: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  throughput_rps: number;
  error_message: string | null;
}

export interface ToolCatalogItem {
  name: string;
  version: string;
  description: string;
  category: string;
  risk_class: string;
  side_effect_class: string;
  required_permissions: string[];
  timeout_seconds: number;
  max_output_bytes: number;
  supported_scopes: string[];
  enabled: boolean;
  input_schema: Record<string, unknown>;
}

export interface EvidenceRecord {
  evidence_id: string;
  source_type: string;
  source_service: string;
  collected_at: string;
  resource_id: string;
  observation: Record<string, unknown>;
  source_ref: string;
  completeness: string;
}

export interface ToolResultEnvelope {
  tool_call_id: string;
  tool_name: string;
  tool_version: string;
  status: string;
  data: Record<string, unknown>;
  evidence: EvidenceRecord[];
  error: { code: string; message: string; retryable: boolean } | null;
  started_at: string;
  completed_at: string;
  duration_ms: number;
  source: string;
  warnings: string[];
  truncated: boolean;
}

export interface ToolCallHistory {
  id: string;
  tool_name: string;
  tool_version: string;
  execution_source: string;
  status: string;
  duration_ms: number;
  truncated: boolean;
  evidence_refs: string[];
  error_code: string | null;
  started_at: string;
}

export interface Investigation {
  id: string;
  workspace_id: string;
  project_id: string;
  service_id: string | null;
  incident_id: string;
  agent_run_id: string | null;
  initiated_by: string;
  status: string;
  objective: string;
  execution_mode: string;
  plan_version: number;
  investigation_plan: string[];
  summary: string;
  candidate_explanations: string[];
  contradictions: string[];
  unresolved_questions: string[];
  critic_findings: Record<string, unknown>;
  budget_snapshot: Record<string, unknown>;
  error_message: string | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
}

export interface InvestigationAgentStatus {
  agent_id: string;
  name: string;
  model_role: string;
  status: string;
  tool_calls_used: number;
  tokens_used: number;
}

export interface InvestigationTask {
  id: string;
  task_id: string;
  assigned_agent_id: string;
  objective: string;
  status: string;
  tool_calls_used: number;
  llm_calls_used: number;
  tokens_used: number;
  estimated_cost_usd: number;
  findings_json: Record<string, unknown>;
  evidence_refs: string[];
  created_at: string;
}

export interface InvestigationTimelineEvent {
  id: string;
  sequence: number;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface RCAHypothesis {
  hypothesis_id: string;
  title: string;
  description: string;
  category: string;
  affected_service: string;
  affected_resource: string;
  proposed_cause: string;
  supporting_evidence_ids: string[];
  opposing_evidence_ids: string[];
  missing_evidence: string[];
  causal_explanation: string;
  confidence_level: string;
  support_score: number;
  status: string;
  revision: number;
}

export interface RCAHypothesisScore {
  hypothesis_id: string;
  weights_version: string;
  is_calibrated_probability: boolean;
  disclaimer: string;
  total_score: number;
  explanation: string;
}

export interface RCAEvidenceLink {
  evidence_id: string;
  hypothesis_id: string;
  relationship: string;
  relevant_observation: string;
  relevance_score: number;
  quality_score: number;
  explanation: string;
  source_ref: string;
}

export interface RCACausalGraph {
  nodes: Array<{
    node_id: string;
    node_type: string;
    title: string;
    description: string;
    evidence_refs: string[];
    confidence_level: string;
  }>;
  edges: Array<{
    source_node_id: string;
    target_node_id: string;
    relationship_type: string;
    explanation: string;
    confidence_level: string;
  }>;
  has_feedback_loop: boolean;
  validation_errors: string[];
}

export interface RCATimelineEvent {
  event_id: string;
  timestamp_utc: string;
  event_kind: string;
  source_service: string;
  description: string;
  evidence_refs: string[];
  timestamp_source: string;
}

export interface RCAReport {
  report_id: string;
  investigation_id: string;
  incident_id: string;
  report_version: number;
  rca_status: string;
  executive_summary: string;
  affected_services: string[];
  observed_symptoms: string[];
  incident_timeline: RCATimelineEvent[];
  selected_root_causes: RCAHypothesis[];
  contributing_factors: string[];
  triggering_events: string[];
  causal_explanation: string;
  causal_graph: RCACausalGraph;
  supporting_evidence: RCAEvidenceLink[];
  opposing_evidence: RCAEvidenceLink[];
  alternative_hypotheses: RCAHypothesis[];
  hypothesis_ranking: RCAHypothesisScore[];
  confidence_assessment: {
    confidence_level: string;
    limitations: string[];
    rationale: string;
  };
  observed_impact: string[];
  unresolved_questions: string[];
  data_limitations: string[];
  critic_review_status: string;
  termination_reason: string;
}

export interface RCAResponse {
  investigation_id: string;
  has_rca: boolean;
  latest_report: RCAReport | null;
  latest_review: {
    verdict: string;
    unsupported_claims: string[];
    contradictions: string[];
    missing_evidence: string[];
    rationale: string;
  } | null;
}

export interface RemediationCandidate {
  candidate_id: string;
  title: string;
  description: string;
  strategy_type: string;
  target_resource: string;
  proposed_action_ids: string[];
  expected_benefits: string[];
  expected_operational_impact: string;
  rollback_feasible: boolean;
  available: boolean;
  rank_score: number;
  risk_assessment: {
    risk_level: string;
    rationale: string;
  };
}

export interface RemediationPlan {
  plan_id: string;
  plan_version: number;
  plan_hash: string;
  status: string;
  target_resources: string[];
  plan_objective: string;
  rollback_possible: boolean;
  expires_at: string;
  steps: Array<{
    step_index: number;
    action_id: string;
    target_resource: string;
    parameters: Record<string, unknown>;
  }>;
  risk_assessment: {
    risk_level: string;
    rationale: string;
  };
}

export interface RemediationStateResponse {
  investigation_id: string;
  has_plan: boolean;
  eligibility: {
    status: string;
    blocking_reasons: string[];
    compatible_action_ids: string[];
  } | null;
  candidates: RemediationCandidate[];
  latest_plan: RemediationPlan | null;
  critic_review: {
    verdict: string;
    rationale: string;
  } | null;
  approvals: Array<{
    approval_id: string;
    plan_id: string;
    plan_version: number;
    status: string;
    requested_by: string;
    decided_by: string | null;
    expires_at: string;
  }>;
  executions: Array<{
    execution_id: string;
    status: string;
    step_results: Array<{
      step_index: number;
      action_id: string;
      status: string;
      details: string;
    }>;
    post_check: {
      outcome: string;
      postconditions_met: boolean;
      details: string;
    } | null;
  }>;
}

export interface VerificationReport {
  run_id: string;
  workload_comparability: {
    comparable: boolean;
    baseline_request_count: number;
    post_request_count: number;
    load_ratio: number;
    reason: string;
  };
  metric_comparisons: Array<{
    metric_name: string;
    healthy_baseline: number | null;
    degraded_value: number | null;
    post_remediation_value: number | null;
    delta_from_degraded: number | null;
  }>;
  criteria_results: Array<{
    criterion_id: string;
    criterion_type: string;
    description: string;
    result: string;
    actual_value: unknown;
    explanation: string;
    critical: boolean;
  }>;
  recovery: {
    classification: string;
    sustained_recovery_verified: boolean;
    stable_windows_passed: number;
    required_stable_windows: number;
    summary: string;
    limitations: string[];
  };
  regression: {
    classification: string;
    detected_regressions: string[];
    note: string;
  };
  recurrence: {
    recurrence_detected: boolean;
    recurrence_type: string;
    details: string;
  };
  rollback_recommendation: {
    recommended: boolean;
    reason: string;
  };
  resolution_recommendation: {
    eligible_for_closure: boolean;
    recommended_incident_status: string;
    requires_human_confirmation: boolean;
    blocking_reasons: string[];
  };
  critic_review: {
    verdict: string;
    rationale: string;
  };
}

export interface MemoryItemRecord {
  memory_id: string;
  workspace_id: string;
  service_name: string;
  memory_type: string;
  title: string;
  summary: string;
  root_cause_summary: string;
  remediation_action_id: string;
  outcome_label: string;
  status: string;
  created_at: string;
}

export interface MemorySearchResponse {
  retrieval_mode: string;
  semantic_status: string;
  total_candidates: number;
  items: Array<{
    memory: MemoryItemRecord;
    lexical_score: number;
    semantic_score: number | null;
    fused_score: number;
    explanation: string;
  }>;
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
  listSandboxScenarios: (workspaceId: string) =>
    request<SandboxScenario[]>(`/api/v1/workspaces/${workspaceId}/sandbox/scenarios`),
  getSandboxStatus: (workspaceId: string) =>
    request<SandboxStatus>(`/api/v1/workspaces/${workspaceId}/sandbox/status`),
  listSandboxApprovals: (workspaceId: string) =>
    request<SandboxApproval[]>(`/api/v1/workspaces/${workspaceId}/sandbox/approvals`),
  requestSandboxActivation: (workspaceId: string, scenarioId: string, durationSeconds = 120) =>
    request<SandboxApproval>(
      `/api/v1/workspaces/${workspaceId}/sandbox/scenarios/${scenarioId}/request-activation`,
      { method: "POST", body: JSON.stringify({ duration_seconds: durationSeconds }) },
    ),
  activateSandboxScenario: (
    workspaceId: string,
    scenarioId: string,
    payload: { approval_id: string; plan_hash: string; duration_seconds: number },
  ) =>
    request<SandboxStatus>(
      `/api/v1/workspaces/${workspaceId}/sandbox/scenarios/${scenarioId}/activate`,
      { method: "POST", body: JSON.stringify(payload) },
    ),
  resetSandbox: (workspaceId: string) =>
    request<SandboxStatus>(`/api/v1/workspaces/${workspaceId}/sandbox/reset`, {
      method: "POST",
    }),
  startLoadTest: (
    workspaceId: string,
    payload: { target: string; concurrency: number; rps: number; duration_seconds: number },
  ) =>
    request<LoadTestRun>(`/api/v1/workspaces/${workspaceId}/sandbox/load-tests`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getLoadTest: (workspaceId: string, runId: string) =>
    request<LoadTestRun>(`/api/v1/workspaces/${workspaceId}/sandbox/load-tests/${runId}`),
  cancelLoadTest: (workspaceId: string, runId: string) =>
    request<LoadTestRun>(`/api/v1/workspaces/${workspaceId}/sandbox/load-tests/${runId}/cancel`, {
      method: "POST",
    }),
  createIncidentFromSymptoms: (
    workspaceId: string,
    payload: {
      project_id: string;
      severity: "low" | "medium" | "high" | "critical";
      title: string;
      observed_symptoms: string;
    },
  ) =>
    request<Incident>(`/api/v1/workspaces/${workspaceId}/sandbox/incidents/from-symptoms`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listTools: (workspaceId: string, category?: string) =>
    request<ToolCatalogItem[]>(
      `/api/v1/workspaces/${workspaceId}/tools${category ? `?category=${encodeURIComponent(category)}` : ""}`,
    ),
  executeTool: (
    workspaceId: string,
    toolName: string,
    payload: {
      arguments: Record<string, unknown>;
      project_id?: string | null;
    },
  ) =>
    request<ToolResultEnvelope>(`/api/v1/workspaces/${workspaceId}/tools/${toolName}/execute`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listToolCalls: (workspaceId: string) =>
    request<ToolCallHistory[]>(`/api/v1/workspaces/${workspaceId}/tool-calls`),
  startInvestigation: (
    workspaceId: string,
    incidentId: string,
    payload: {
      objective?: string;
      execution_mode?:
        | "deterministic_test"
        | "litellm"
        | "antigravity_interactive"
        | "antigravity_delegated"
        | "codex_app_server";
    },
  ) =>
    request<Investigation>(
      `/api/v1/workspaces/${workspaceId}/incidents/${incidentId}/investigations`,
      { method: "POST", body: JSON.stringify(payload) },
    ),
  listInvestigations: (workspaceId: string) =>
    request<Investigation[]>(`/api/v1/workspaces/${workspaceId}/investigations`),
  getInvestigation: (workspaceId: string, investigationId: string) =>
    request<Investigation>(`/api/v1/workspaces/${workspaceId}/investigations/${investigationId}`),
  getInvestigationAgents: (workspaceId: string, investigationId: string) =>
    request<InvestigationAgentStatus[]>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/agents`,
    ),
  getInvestigationTasks: (workspaceId: string, investigationId: string) =>
    request<InvestigationTask[]>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/tasks`,
    ),
  getInvestigationEvidence: (workspaceId: string, investigationId: string) =>
    request<EvidenceRecord[]>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/evidence`,
    ),
  getInvestigationTimeline: (workspaceId: string, investigationId: string) =>
    request<InvestigationTimelineEvent[]>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/timeline`,
    ),
  cancelInvestigation: (workspaceId: string, investigationId: string) =>
    request<Investigation>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/cancel`,
      { method: "POST" },
    ),
  resumeInvestigation: (workspaceId: string, investigationId: string) =>
    request<Investigation>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/resume`,
      { method: "POST" },
    ),
  getInvestigationRca: (workspaceId: string, investigationId: string) =>
    request<RCAResponse>(`/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/rca`),
  getInvestigationRcaHypotheses: (workspaceId: string, investigationId: string) =>
    request<RCAHypothesis[]>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/rca/hypotheses`,
    ),
  getInvestigationRemediation: (workspaceId: string, investigationId: string) =>
    request<RemediationStateResponse>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/remediation`,
    ),
  createRemediationPlan: (workspaceId: string, investigationId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/remediation`,
      { method: "POST" },
    ),
  requestRemediationApproval: (workspaceId: string, planId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/remediation/plans/${planId}/request-approval`,
      { method: "POST" },
    ),
  approveRemediation: (workspaceId: string, approvalId: string, reason = "Approved in UI") =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/remediation/approvals/${approvalId}/approve`,
      { method: "POST", body: JSON.stringify({ reason }) },
    ),
  rejectRemediation: (workspaceId: string, approvalId: string, reason = "Rejected in UI") =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/remediation/approvals/${approvalId}/reject`,
      { method: "POST", body: JSON.stringify({ reason }) },
    ),
  executeRemediationPlan: (workspaceId: string, planId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/remediation/plans/${planId}/execute`,
      { method: "POST" },
    ),
  getInvestigationVerification: (workspaceId: string, investigationId: string) =>
    request<{
      investigation_id: string;
      has_verification: boolean;
      latest_report: VerificationReport | null;
    }>(`/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/verification`),
  runInvestigationVerification: (workspaceId: string, investigationId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/verification`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  confirmIncidentClosure: (workspaceId: string, incidentId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/incidents/${incidentId}/confirm-closure`,
      { method: "POST" },
    ),
  listMemories: (workspaceId: string, memoryType?: string) =>
    request<MemoryItemRecord[]>(
      `/api/v1/workspaces/${workspaceId}/memory${memoryType ? `?memory_type=${encodeURIComponent(memoryType)}` : ""}`,
    ),
  searchMemories: (workspaceId: string, queryText: string) =>
    request<MemorySearchResponse>(`/api/v1/workspaces/${workspaceId}/memory/search`, {
      method: "POST",
      body: JSON.stringify({ query_text: queryText }),
    }),
  reviewMemory: (workspaceId: string, memoryId: string, status: "VERIFIED" | "REJECTED") =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/memory/${memoryId}/review`,
      { method: "POST", body: JSON.stringify({ status }) },
    ),
  archiveMemory: (workspaceId: string, memoryId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/memory/${memoryId}/archive`,
      { method: "POST" },
    ),
  getDashboardOverview: (workspaceId: string, window: "24h" | "7d" | "30d" | "all" = "7d") =>
    request<DashboardOverview>(
      `/api/v1/workspaces/${workspaceId}/dashboard/overview?window=${window}`,
    ),
  getDashboardAgents: (workspaceId: string) =>
    request<AgentAnalyticsItem[]>(`/api/v1/workspaces/${workspaceId}/dashboard/agents`),
  getDashboardServices: (workspaceId: string) =>
    request<DashboardServicesResponse>(`/api/v1/workspaces/${workspaceId}/dashboard/services`),
  getDashboardUsage: (workspaceId: string) =>
    request<DashboardUsageResponse>(`/api/v1/workspaces/${workspaceId}/dashboard/usage`),
  searchDashboard: (workspaceId: string, q: string) =>
    request<DashboardSearchResponse>(
      `/api/v1/workspaces/${workspaceId}/dashboard/search?q=${encodeURIComponent(q)}`,
    ),
  getInvestigationGraph: (workspaceId: string, investigationId: string) =>
    request<AgentGraphSnapshot>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/graph`,
    ),
  listRemediationApprovals: (workspaceId: string) =>
    request<RemediationApprovalInboxItem[]>(
      `/api/v1/workspaces/${workspaceId}/remediation/approvals`,
    ),
  getObservabilitySummary: (workspaceId: string) =>
    request<ObservabilitySummaryResponse>(
      `/api/v1/workspaces/${workspaceId}/observability/summary`,
    ),
  getEvaluationDatasets: (workspaceId: string) =>
    request<EvaluationDatasetSummary>(`/api/v1/workspaces/${workspaceId}/evaluations/datasets`),
  listEvaluationRuns: (workspaceId: string) =>
    request<EvaluationRunSummary[]>(`/api/v1/workspaces/${workspaceId}/evaluations/runs`),
  getEvaluationRunCases: (workspaceId: string, runId: string) =>
    request<Array<Record<string, unknown>>>(
      `/api/v1/workspaces/${workspaceId}/evaluations/runs/${runId}/cases`,
    ),
  getEvaluationComparisons: (workspaceId: string) =>
    request<EvaluationComparisonResponse>(
      `/api/v1/workspaces/${workspaceId}/evaluations/comparisons`,
    ),
  listRuntimes: (workspaceId: string) =>
    request<RuntimeHealthItem[]>(`/api/v1/workspaces/${workspaceId}/runtimes`),
  listPendingExternalTasks: (workspaceId: string, investigationId?: string) =>
    request<Array<Record<string, unknown>>>(
      `/api/v1/workspaces/${workspaceId}/external-tasks/pending${
        investigationId ? `?investigation_id=${encodeURIComponent(investigationId)}` : ""
      }`,
    ),
  getOptimizationPolicy: (workspaceId: string) =>
    request<OptimizationPolicyConfig>(`/api/v1/workspaces/${workspaceId}/optimization/policy`),
  updateOptimizationPolicy: (workspaceId: string, payload: OptimizationPolicyConfig) =>
    request<OptimizationPolicyConfig>(`/api/v1/workspaces/${workspaceId}/optimization/policy`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getInvestigationOptimization: (workspaceId: string, investigationId: string) =>
    request<OptimizationTelemetry>(
      `/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/optimization`,
    ),
  listConversations: (workspaceId: string) =>
    request<ConversationItem[]>(`/api/v1/workspaces/${workspaceId}/assistant/conversations`),
  createConversation: (
    workspaceId: string,
    payload: { title?: string; service_name?: string; preferred_runtime?: string },
  ) =>
    request<ConversationItem>(`/api/v1/workspaces/${workspaceId}/assistant/conversations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateConversation: (
    workspaceId: string,
    conversationId: string,
    payload: { title?: string; status?: "ACTIVE" | "ARCHIVED"; preferred_runtime?: string },
  ) =>
    request<ConversationItem>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
    ),
  deleteConversation: (workspaceId: string, conversationId: string) =>
    request<{ status: string }>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}`,
      { method: "DELETE" },
    ),
  listMessages: (workspaceId: string, conversationId: string) =>
    request<AssistantMessage[]>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}/messages`,
    ),
  sendAssistantMessage: (
    workspaceId: string,
    conversationId: string,
    payload: {
      content: string;
      idempotency_key?: string;
      service_name?: string;
      execution_mode?: string;
    },
  ) =>
    request<SendMessageResponse>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  cancelAssistantRun: (workspaceId: string, runId: string) =>
    request<AssistantRunItem>(`/api/v1/workspaces/${workspaceId}/assistant/runs/${runId}/cancel`, {
      method: "POST",
    }),
  listMonitoringRules: (workspaceId: string) =>
    request<MonitoringRuleItem[]>(`/api/v1/workspaces/${workspaceId}/monitoring/rules`),
  createMonitoringRule: (
    workspaceId: string,
    payload: {
      name: string;
      service_name: string;
      metric_name: string;
      comparison: string;
      threshold: number;
      severity: string;
      auto_investigation_policy: string;
    },
  ) =>
    request<MonitoringRuleItem>(`/api/v1/workspaces/${workspaceId}/monitoring/rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  evaluateMonitoringRule: (
    workspaceId: string,
    ruleId: string,
    payload: { samples: number[]; telemetry_available: boolean },
  ) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/monitoring/rules/${ruleId}/evaluate`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  listMonitoringAlerts: (workspaceId: string) =>
    request<MonitoringAlertItem[]>(`/api/v1/workspaces/${workspaceId}/monitoring/alerts`),
  ackMonitoringAlert: (workspaceId: string, alertId: string) =>
    request<MonitoringAlertItem>(
      `/api/v1/workspaces/${workspaceId}/monitoring/alerts/${alertId}/acknowledge`,
      { method: "POST" },
    ),
  resolveMonitoringAlert: (workspaceId: string, alertId: string) =>
    request<MonitoringAlertItem>(
      `/api/v1/workspaces/${workspaceId}/monitoring/alerts/${alertId}/resolve`,
      { method: "POST" },
    ),
  listScheduledJobs: (workspaceId: string) =>
    request<ScheduledJobItem[]>(`/api/v1/workspaces/${workspaceId}/scheduled-jobs`),
  createScheduledJob: (
    workspaceId: string,
    payload: { name: string; job_type: string; interval_seconds: number; service_name?: string },
  ) =>
    request<ScheduledJobItem>(`/api/v1/workspaces/${workspaceId}/scheduled-jobs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  triggerScheduledJob: (workspaceId: string, jobId: string) =>
    request<ScheduledJobRunItem | null>(
      `/api/v1/workspaces/${workspaceId}/scheduled-jobs/${jobId}/trigger`,
      { method: "POST" },
    ),
  listNotifications: (workspaceId: string) =>
    request<NotificationListResponse>(`/api/v1/workspaces/${workspaceId}/notifications`),
  markNotificationRead: (workspaceId: string, notificationId: string) =>
    request<NotificationItem>(
      `/api/v1/workspaces/${workspaceId}/notifications/${notificationId}/read`,
      { method: "POST" },
    ),
  generateReport: (workspaceId: string, reportType = "CURRENT_SYSTEM_HEALTH") =>
    request<OperationalReportItem>(
      `/api/v1/workspaces/${workspaceId}/reports?report_type=${encodeURIComponent(reportType)}`,
    ),
  listConversations: (workspaceId: string) =>
    request<ConversationItem[]>(`/api/v1/workspaces/${workspaceId}/assistant/conversations`),
  createConversation: (
    workspaceId: string,
    payload: { title?: string; service_name?: string; preferred_runtime?: string },
  ) =>
    request<ConversationItem>(`/api/v1/workspaces/${workspaceId}/assistant/conversations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateConversation: (
    workspaceId: string,
    conversationId: string,
    payload: { title?: string; status?: "ACTIVE" | "ARCHIVED"; preferred_runtime?: string },
  ) =>
    request<ConversationItem>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
    ),
  deleteConversation: (workspaceId: string, conversationId: string) =>
    request<{ status: string }>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}`,
      { method: "DELETE" },
    ),
  listMessages: (workspaceId: string, conversationId: string) =>
    request<AssistantMessage[]>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}/messages`,
    ),
  sendAssistantMessage: (
    workspaceId: string,
    conversationId: string,
    payload: {
      content: string;
      idempotency_key?: string;
      service_name?: string;
      execution_mode?: string;
    },
  ) =>
    request<SendMessageResponse>(
      `/api/v1/workspaces/${workspaceId}/assistant/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  cancelAssistantRun: (workspaceId: string, runId: string) =>
    request<AssistantRunItem>(
      `/api/v1/workspaces/${workspaceId}/assistant/runs/${runId}/cancel`,
      { method: "POST" },
    ),
  listMonitoringRules: (workspaceId: string) =>
    request<MonitoringRuleItem[]>(`/api/v1/workspaces/${workspaceId}/monitoring/rules`),
  createMonitoringRule: (
    workspaceId: string,
    payload: {
      name: string;
      service_name: string;
      metric_name: string;
      comparison: string;
      threshold: number;
      severity: string;
      auto_investigation_policy: string;
    },
  ) =>
    request<MonitoringRuleItem>(`/api/v1/workspaces/${workspaceId}/monitoring/rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  evaluateMonitoringRule: (
    workspaceId: string,
    ruleId: string,
    payload: { samples: number[]; telemetry_available: boolean },
  ) =>
    request<Record<string, unknown>>(
      `/api/v1/workspaces/${workspaceId}/monitoring/rules/${ruleId}/evaluate`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  listMonitoringAlerts: (workspaceId: string) =>
    request<MonitoringAlertItem[]>(`/api/v1/workspaces/${workspaceId}/monitoring/alerts`),
  ackMonitoringAlert: (workspaceId: string, alertId: string) =>
    request<MonitoringAlertItem>(
      `/api/v1/workspaces/${workspaceId}/monitoring/alerts/${alertId}/acknowledge`,
      { method: "POST" },
    ),
  resolveMonitoringAlert: (workspaceId: string, alertId: string) =>
    request<MonitoringAlertItem>(
      `/api/v1/workspaces/${workspaceId}/monitoring/alerts/${alertId}/resolve`,
      { method: "POST" },
    ),
  listScheduledJobs: (workspaceId: string) =>
    request<ScheduledJobItem[]>(`/api/v1/workspaces/${workspaceId}/scheduled-jobs`),
  createScheduledJob: (
    workspaceId: string,
    payload: { name: string; job_type: string; interval_seconds: number; service_name?: string },
  ) =>
    request<ScheduledJobItem>(`/api/v1/workspaces/${workspaceId}/scheduled-jobs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  triggerScheduledJob: (workspaceId: string, jobId: string) =>
    request<ScheduledJobRunItem | null>(
      `/api/v1/workspaces/${workspaceId}/scheduled-jobs/${jobId}/trigger`,
      { method: "POST" },
    ),
  listNotifications: (workspaceId: string) =>
    request<NotificationListResponse>(`/api/v1/workspaces/${workspaceId}/notifications`),
  markNotificationRead: (workspaceId: string, notificationId: string) =>
    request<NotificationItem>(
      `/api/v1/workspaces/${workspaceId}/notifications/${notificationId}/read`,
      { method: "POST" },
    ),
  generateReport: (workspaceId: string, reportType = "CURRENT_SYSTEM_HEALTH") =>
    request<OperationalReportItem>(
      `/api/v1/workspaces/${workspaceId}/reports?report_type=${encodeURIComponent(reportType)}`,
    ),
};

export interface DashboardOverview {
  workspace_id: string;
  window: string;
  generated_at: string;
  counts: {
    total_incidents: number;
    open_incidents: number;
    active_investigations: number;
    completed_investigations: number;
    pending_approvals: number;
    agent_remediated_recoveries: number;
    human_remediated_recoveries: number;
    external_or_cleanup_recoveries: number;
    blocked_remediations: number;
    total_memories: number;
    verified_memories: number;
  };
  incident_severity_breakdown: Record<string, number>;
  investigation_status_breakdown: Record<string, number>;
  recovery_attribution_breakdown: Record<string, number>;
  recent_incidents: Array<{
    id: string;
    title: string;
    severity: string;
    status: string;
    created_at: string;
  }>;
  recent_investigations: Array<{
    id: string;
    incident_id: string;
    status: string;
    execution_mode: string;
    summary: string;
    created_at: string;
  }>;
  limitations: string[];
}

export interface AgentAnalyticsItem {
  agent_id: string;
  name: string;
  version: string;
  model_role: string;
  description: string;
  responsibilities: string[];
  allowed_tools: string[];
  enabled: boolean;
  total_invocations: number;
  completed_count: number;
  failed_count: number;
  deterministic_test_invocations: number;
  litellm_invocations: number;
  total_tool_calls: number;
  total_tokens: number;
  estimated_cost_usd: number;
}

export interface DashboardServicesResponse {
  workspace_id: string;
  services: Array<{
    id: string;
    project_id: string;
    name: string;
    environment: string;
    open_incidents: number;
    metadata: Record<string, unknown>;
  }>;
  sandbox_status: Record<string, unknown>;
}

export interface DashboardUsageResponse {
  workspace_id: string;
  cost_tracking_status: string;
  llm_configured: boolean;
  by_execution_mode: Record<
    string,
    { tasks: number; tokens: number; cost_usd: number; llm_calls: number }
  >;
  by_agent: Array<{
    agent_id: string;
    tokens: number;
    cost_usd: number;
    tool_calls: number;
  }>;
  tool_call_summary: {
    recent_count: number;
    avg_duration_ms: number;
    error_count: number;
  };
}

export interface DashboardSearchResponse {
  query: string;
  incidents: Array<{ id: string; title: string; severity: string; status: string }>;
  investigations: Array<{ id: string; incident_id: string; status: string; summary: string }>;
  memories: Array<{ id: string; memory_type: string; title: string; status: string }>;
  tools: Array<{ name: string; category: string; description: string }>;
}

export interface GraphNode {
  id: string;
  label: string;
  role: string;
  status: string;
  task_id?: string | null;
  execution_mode: string;
  tool_calls_used: number;
  llm_calls_used: number;
  tokens_used: number;
  estimated_cost_usd: number;
  evidence_count: number;
  summary: string;
  allowed_tools: string[];
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  edge_type: string;
}

export interface AgentGraphSnapshot {
  investigation_id: string;
  investigation_status: string;
  execution_mode: string;
  is_static_preview: boolean;
  nodes: GraphNode[];
  edges: GraphEdge[];
  limitations: string[];
}

export interface RemediationApprovalInboxItem {
  id: string;
  plan_record_id: string;
  investigation_id: string;
  incident_id: string;
  plan_version: number;
  plan_hash: string;
  status: string;
  action_id: string;
  eligibility_status: string;
  requested_by: string;
  approved_by: string | null;
  reason: string;
  expires_at: string | null;
  created_at: string;
}

export interface ObservabilitySummaryResponse {
  workspace_id: string;
  prometheus_url: string;
  audit_logs: Array<{
    id: string;
    action: string;
    target_type: string;
    target_id: string;
    metadata: Record<string, unknown>;
    created_at: string;
  }>;
  tool_traces: Array<{
    id: string;
    trace_id: string;
    request_id: string;
    tool_name: string;
    status: string;
    duration_ms: number;
    execution_source: string;
    created_at: string;
  }>;
}

export interface EvaluationDatasetSummary {
  workspace_id: string;
  status: "AVAILABLE" | "NOT_RUN";
  metadata: {
    version: string;
    total_cases: number;
    unique_scenario_families: number;
    split_counts: Record<string, number>;
  } | null;
  families: Record<string, number>;
}

export interface EvaluationRunSummary {
  run_id: string;
  experiment_id: string;
  execution_mode: string;
  status: string;
  total_cases: number;
  completed_cases: number;
  limitations: string[];
}

export interface EvaluationComparisonResponse {
  workspace_id: string;
  rows: Array<Record<string, unknown>>;
  real_llm_status: string;
  real_embeddings_status: string;
}

export interface RuntimeHealthItem {
  mode: string;
  display_name: string;
  status:
    | "INSTALLED"
    | "AUTHENTICATION_REQUIRED"
    | "MCP_CONNECTED"
    | "INTERACTIVE_READY"
    | "AUTONOMOUS_READY"
    | "WAITING_FOR_USER"
    | "READY"
    | "NOT_INSTALLED"
    | "NOT_AUTHENTICATED"
    | "BUSY"
    | "DISCONNECTED"
    | "QUOTA_EXHAUSTED"
    | "UNSUPPORTED";
  installed: boolean;
  authenticated: boolean;
  autonomous_supported: boolean;
  version: string;
  selected_model: string;
  active_tasks: number;
  pending_tasks: number;
  quota_warning?: string | null;
  error_message?: string | null;
  setup_instructions: string;
}

export interface OptimizationPolicyConfig {
  policy_version: string;
  mode: "baseline" | "optimized" | "experimental";
  adaptive_routing_enabled: boolean;
  task_deduplication_enabled: boolean;
  evidence_caching_enabled: boolean;
  context_compression_enabled: boolean;
  early_stopping_enabled: boolean;
  max_parallel_tasks: number;
  max_follow_up_rounds: number;
  cache_ttl_seconds: number;
  safety_controls_locked: boolean;
}

export interface OptimizationTelemetry {
  policy: OptimizationPolicyConfig;
  complexity: {
    level: string;
    score: number;
    recommended_specialist_budget: number;
    reasons: string[];
  } | null;
  routing_decisions: Array<{
    agent_id: string;
    selected: boolean;
    reason: string;
    priority: number;
  }>;
  skipped_agents: string[];
  task_dag: {
    node_count: number;
    edge_count: number;
    critical_path_length: number;
    critical_path: string[];
  } | null;
  deduplicated_tasks_count: number;
  cache_hits: number;
  cache_misses: number;
  sufficiency: {
    outcome: string;
    should_stop_collecting: boolean;
    independent_groups_count: number;
    rationale: string;
  } | null;
  reasoning_provenance: Record<string, string>;
}

export interface ConversationItem {
  id: string;
  workspace_id: string;
  project_id: string | null;
  user_id: string;
  title: string;
  status: string;
  service_name: string | null;
  active_investigation_id: string | null;
  preferred_runtime: string;
  summary: string;
  resource_links: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AssistantContentBlock {
  block_type: string;
  title: string;
  data: Record<string, unknown>;
}

export interface AssistantMessage {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  content_blocks: AssistantContentBlock[];
  evidence_refs: Array<Record<string, unknown>>;
  run_id: string | null;
  created_at: string;
}

export interface AssistantRunItem {
  id: string;
  conversation_id: string;
  workspace_id: string;
  status: string;
  intent: string;
  intent_provenance: string;
  execution_mode: string;
  workflow_selected: string;
  linked_investigation_id: string | null;
  waiting_instruction: string | null;
  error_message: string | null;
  created_at: string;
}

export interface SendMessageResponse {
  user_message: AssistantMessage;
  assistant_message: AssistantMessage | null;
  run: AssistantRunItem;
}

export interface MonitoringRuleItem {
  id: string;
  workspace_id: string;
  name: string;
  service_name: string;
  metric_name: string;
  comparison: string;
  threshold: number;
  severity: string;
  enabled: boolean;
  auto_investigation_policy: string;
  rule_version: number;
  created_at: string;
}

export interface MonitoringAlertItem {
  id: string;
  workspace_id: string;
  rule_id: string;
  service_name: string;
  fingerprint: string;
  status: string;
  severity: string;
  summary: string;
  observed_value: number | null;
  threshold_value: number;
  sample_count: number;
  linked_incident_id: string | null;
  linked_investigation_id: string | null;
  first_observed_at: string;
  last_observed_at: string;
}

export interface ScheduledJobItem {
  id: string;
  workspace_id: string;
  name: string;
  job_type: string;
  service_name: string | null;
  interval_seconds: number;
  enabled: boolean;
  next_run_at: string;
  last_run_at: string | null;
}

export interface ScheduledJobRunItem {
  id: string;
  job_id: string;
  status: string;
  summary: string;
  started_at: string;
}

export interface NotificationItem {
  id: string;
  category: string;
  severity: string;
  title: string;
  message: string;
  deep_link: string | null;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  unread_count: number;
}

export interface OperationalReportItem {
  report_type: string;
  workspace_id: string;
  generated_at: string;
  health_classification: "Healthy" | "Degraded" | "Unavailable" | "Unknown";
  metrics: Record<string, number>;
  summary: string;
}
