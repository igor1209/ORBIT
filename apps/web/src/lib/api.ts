// Typed client for the ORBIT API. Mirrors the Pydantic schemas in apps/api/src/orbit.

export type ComponentStatus = { status: "ok" | "error"; detail: string | null };
export type Health = {
  status: "ok" | "degraded";
  version: string;
  components: Record<string, ComponentStatus>;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  plan: string;
  created_at: string;
};

export type WorkflowNode = {
  id: string;
  type: string;
  name: string;
  config: Record<string, unknown>;
  position: { x: number; y: number };
};
export type WorkflowEdge = { id: string; source: string; target: string; source_handle: string };
export type WorkflowDefinition = {
  schema_version: 1;
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
};
export type ValidationIssue = {
  code: string;
  message: string;
  node_id: string | null;
  edge_id: string | null;
  path?: string | null;
};

export type NodeType = {
  type: string;
  category: "trigger" | "logic" | "data";
  label: string;
  outputs: string[];
  accepts_input: boolean;
  multi_input: boolean;
  executable?: boolean;
  config_schema?: Record<string, unknown> | null;
};

export type WorkflowSummary = {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
  latest_published_version: number | null;
  has_draft: boolean;
  webhook_enabled: boolean;
};
export type VersionSummary = {
  version: number;
  state: "draft" | "published";
  created_at: string;
  published_at: string | null;
};
export type VersionDetail = VersionSummary & { definition: WorkflowDefinition };
export type ValidationResult = { valid: boolean; issues: ValidationIssue[] };

export type WorkflowDetail = WorkflowSummary & {
  versions: VersionSummary[];
  draft: WorkflowDefinition | null;
  draft_issues: ValidationIssue[];
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown,
  ) {
    super(message);
  }
}

const API_KEY_STORAGE = "orbit.apiKey";

/** Optional API key for this browser. Without one, a development API treats you as owner. */
export const browserKey = {
  get: () => localStorage.getItem(API_KEY_STORAGE),
  set: (token: string | null) =>
    token ? localStorage.setItem(API_KEY_STORAGE, token) : localStorage.removeItem(API_KEY_STORAGE),
};

function authHeader(): Record<string, string> {
  const token = browserKey.get();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...authHeader(), ...init?.headers },
  });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw toApiError(res.status, body);
  return body as T;
}

function toApiError(status: number, body: unknown): ApiError {
  if (body && typeof body === "object") {
    if ("error" in body) {
      const e = (body as { error: { code: string; message: string; details: unknown } }).error;
      return new ApiError(status, e.code, e.message, e.details);
    }
    if ("detail" in body) {
      // FastAPI request validation (422) shape.
      return new ApiError(status, "invalid_request", "The request is invalid", body.detail);
    }
  }
  return new ApiError(status, "http_error", `Request failed with status ${status}`, body);
}

const json = (data: unknown): RequestInit => ({ body: JSON.stringify(data) });

export const api = {
  // /health/ready answers 503 with a body when degraded; both are valid readings.
  health: async (): Promise<Health> => {
    const res = await fetch("/health/ready");
    if (res.status !== 200 && res.status !== 503) throw toApiError(res.status, null);
    return (await res.json()) as Health;
  },
  createOrganization: (name: string, slug: string) =>
    request<Organization>("/api/v1/organizations", { method: "POST", ...json({ name, slug }) }),
  /** Organizations this browser's API key can open (all of them for the dev owner). */
  listOrganizations: () => request<Organization[]>("/api/v1/organizations"),
  getOrganization: (id: string) => request<Organization>(`/api/v1/organizations/${id}`),
  listWorkflows: (org: string) =>
    request<WorkflowSummary[]>(`/api/v1/organizations/${org}/workflows`),
  getWorkflow: (org: string, id: string) =>
    request<WorkflowDetail>(`/api/v1/organizations/${org}/workflows/${id}`),
  createWorkflow: (org: string, name: string, description: string) =>
    request<WorkflowDetail>(`/api/v1/organizations/${org}/workflows`, {
      method: "POST",
      ...json({ name, description }),
    }),
  saveDraft: (org: string, id: string, definition: unknown) =>
    request<WorkflowDetail>(`/api/v1/organizations/${org}/workflows/${id}/draft`, {
      method: "PUT",
      ...json(definition),
    }),
  publish: (org: string, id: string) =>
    request<VersionDetail>(`/api/v1/organizations/${org}/workflows/${id}/publish`, {
      method: "POST",
    }),
  getVersion: (org: string, id: string, version: number) =>
    request<VersionDetail>(`/api/v1/organizations/${org}/workflows/${id}/versions/${version}`),
  nodeTypes: () => request<NodeType[]>("/api/v1/node-types"),
  validateDefinition: (definition: unknown) =>
    request<ValidationResult>("/api/v1/workflow-definitions/validate", {
      method: "POST",
      ...json(definition),
    }),
};

// ── Executions ────────────────────────────────────────────────────────────────

export type ExecutionStatus =
  | "CREATED"
  | "QUEUED"
  | "RUNNING"
  | "WAITING"
  | "PAUSED"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED"
  | "TIMED_OUT";
export type StepStatus =
  "PENDING" | "QUEUED" | "RUNNING" | "WAITING" | "COMPLETED" | "FAILED" | "SKIPPED" | "CANCELLED";
export type ExecutionError = { code: string; message: string; node_id?: string | null };

export type ExecutionSummary = {
  id: string;
  workflow_id: string;
  workflow_name: string;
  workflow_version: number;
  retry_of_id: string | null;
  status: ExecutionStatus;
  trigger_type: "manual" | "webhook" | "schedule";
  environment: Environment | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  error: ExecutionError | null;
};

export type ExecutionStep = {
  node_id: string;
  node_name: string;
  node_type: string;
  status: StepStatus;
  attempt: number;
  max_attempts: number;
  input: unknown;
  output: unknown;
  error: ExecutionError | null;
  output_handle: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
};

export type ExecutionDetail = ExecutionSummary & {
  input: unknown;
  output: unknown;
  variables: Record<string, unknown>;
  steps: ExecutionStep[];
  diagnosis: { cause: string; action: string } | null;
};

export type Page<T> = { items: T[]; next_cursor: string | null };

export const TERMINAL: ExecutionStatus[] = ["COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"];

export const executions = {
  run: (org: string, workflowId: string, input: unknown, idempotencyKey: string) =>
    request<ExecutionDetail>(`/api/v1/organizations/${org}/workflows/${workflowId}/executions`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      ...json({ input }),
    }),
  list: (
    org: string,
    params: { workflow_id?: string; status?: ExecutionStatus; cursor?: string; limit?: number },
  ) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v !== undefined) qs.set(k, String(v));
    return request<Page<ExecutionSummary>>(`/api/v1/organizations/${org}/executions?${qs}`);
  },
  get: (org: string, id: string) =>
    request<ExecutionDetail>(`/api/v1/organizations/${org}/executions/${id}`),
  cancel: (org: string, id: string) =>
    request<ExecutionDetail>(`/api/v1/organizations/${org}/executions/${id}/cancel`, {
      method: "POST",
    }),
  retry: (org: string, id: string) =>
    request<ExecutionDetail>(`/api/v1/organizations/${org}/executions/${id}/retry`, {
      method: "POST",
    }),
};

// ---- Webhooks & data store ----

export type WebhookSecret = { token: string; path: string };
export type Collection = { name: string; records: number; updated_at: string };
export type DataRecord = { key: string; data: unknown; created_at: string; updated_at: string };

export const hooks = {
  rotate: (org: string, workflowId: string) =>
    request<WebhookSecret>(`/api/v1/organizations/${org}/workflows/${workflowId}/webhook`, {
      method: "POST",
    }),
  disable: (org: string, workflowId: string) =>
    request<null>(`/api/v1/organizations/${org}/workflows/${workflowId}/webhook`, {
      method: "DELETE",
    }),
};

export const data = {
  collections: (org: string) => request<Collection[]>(`/api/v1/organizations/${org}/collections`),
  records: (org: string, collection: string) =>
    request<DataRecord[]>(
      `/api/v1/organizations/${org}/collections/${encodeURIComponent(collection)}/records`,
    ),
};

// ---- AI ----

export type Credential = { id: string; name: string; provider: "anthropic"; created_at: string };
export type ModelInfo = {
  provider: string;
  id: string;
  label: string;
  tools: boolean;
  max_output_tokens: number;
  input_price: number;
  output_price: number;
};
export type ToolSpec = { name: string; description: string };
export type AgentInput = {
  description: string;
  instructions: string;
  provider: "anthropic";
  model: string;
  credential_id: string | null;
  tools: string[];
  delegates: string[];
  max_iterations: number;
  max_tool_calls: number;
  max_output_tokens: number;
  status: "active" | "paused";
};
export type Agent = AgentInput & {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  ready: boolean;
  problems: string[];
};
export type UsageRow = {
  agent: string | null;
  model: string;
  calls: number;
  errors: number;
  input_tokens: number;
  output_tokens: number;
  avg_latency_ms: number;
  estimated_cost_usd: number | null;
};
export type Approval = {
  id: string;
  execution_id: string;
  node_id: string;
  title: string;
  details: unknown;
  status: "pending" | "approved" | "rejected" | "cancelled";
  comment: string | null;
  created_at: string;
  decided_at: string | null;
};

const orgPath = (org: string) => `/api/v1/organizations/${org}`;

export const ai = {
  models: () => request<ModelInfo[]>("/api/v1/ai/models"),
  tools: () => request<ToolSpec[]>("/api/v1/ai/tools"),
  credentials: (org: string) => request<Credential[]>(`${orgPath(org)}/credentials`),
  createCredential: (org: string, body: { name: string; provider: "anthropic"; secret: string }) =>
    request<Credential>(`${orgPath(org)}/credentials`, { method: "POST", ...json(body) }),
  deleteCredential: (org: string, id: string) =>
    request<null>(`${orgPath(org)}/credentials/${id}`, { method: "DELETE" }),
  agents: (org: string) => request<Agent[]>(`${orgPath(org)}/agents`),
  agent: (org: string, id: string) => request<Agent>(`${orgPath(org)}/agents/${id}`),
  createAgent: (org: string, body: AgentInput & { name: string }) =>
    request<Agent>(`${orgPath(org)}/agents`, { method: "POST", ...json(body) }),
  updateAgent: (org: string, id: string, body: AgentInput) =>
    request<Agent>(`${orgPath(org)}/agents/${id}`, { method: "PUT", ...json(body) }),
  testAgent: (org: string, id: string, task: string) =>
    request<{ answer: string; trace: unknown[] }>(`${orgPath(org)}/agents/${id}/test`, {
      method: "POST",
      ...json({ task }),
    }),
  usage: (org: string) => request<UsageRow[]>(`${orgPath(org)}/ai/usage`),
  approvals: (org: string, status?: Approval["status"]) =>
    request<Approval[]>(`${orgPath(org)}/approvals${status ? `?status=${status}` : ""}`),
  decide: (org: string, id: string, approve: boolean, comment: string | null) =>
    request<Approval>(`${orgPath(org)}/approvals/${id}/decision`, {
      method: "POST",
      ...json({ approve, comment }),
    }),
};

export type Environment = "development" | "staging" | "production";
export type Role = "viewer" | "operator" | "developer" | "admin" | "owner";
export const ROLES: Role[] = ["viewer", "operator", "developer", "admin", "owner"];
export type Member = {
  id: string;
  email: string;
  name: string;
  role: Role;
  status: "active" | "removed";
  created_at: string;
};
export type ApiKey = {
  id: string;
  name: string;
  prefix: string;
  member_id: string;
  role: Role;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
};
export type AuditEvent = {
  id: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  data: Record<string, unknown>;
  created_at: string;
};
export type Deployment = {
  id: string;
  workflow_id: string;
  environment: Environment;
  version: number;
  previous_version: number | null;
  note: string;
  deployed_by: string;
  created_at: string;
};
export type VariableScopes = Record<"global" | Environment, Record<string, unknown>>;

export const access = {
  members: (org: string) => request<Member[]>(`${orgPath(org)}/members`),
  addMember: (org: string, body: { email: string; name: string; role: Role }) =>
    request<Member>(`${orgPath(org)}/members`, { method: "POST", ...json(body) }),
  updateMember: (org: string, id: string, body: { role: Role; status: Member["status"] }) =>
    request<Member>(`${orgPath(org)}/members/${id}`, { method: "PUT", ...json(body) }),
  keys: (org: string) => request<ApiKey[]>(`${orgPath(org)}/api-keys`),
  createKey: (
    org: string,
    body: { name: string; member_id: string; role: Role; expires_in_days: number | null },
  ) =>
    request<ApiKey & { token: string }>(`${orgPath(org)}/api-keys`, {
      method: "POST",
      ...json(body),
    }),
  revokeKey: (org: string, id: string) =>
    request<null>(`${orgPath(org)}/api-keys/${id}`, { method: "DELETE" }),
  audit: (org: string, before?: string) =>
    request<AuditEvent[]>(
      `${orgPath(org)}/audit?limit=50${before ? `&before=${encodeURIComponent(before)}` : ""}`,
    ),
  variables: (org: string) => request<VariableScopes>(`${orgPath(org)}/environments/variables`),
  putVariables: (org: string, scope: keyof VariableScopes, values: Record<string, unknown>) =>
    request<null>(`${orgPath(org)}/environments/${scope}/variables`, {
      method: "PUT",
      ...json(values),
    }),
  deployments: (org: string, wf: string) =>
    request<Deployment[]>(`${orgPath(org)}/workflows/${wf}/deployments`),
  deploy: (
    org: string,
    wf: string,
    body: { environment: Environment; version: number; note: string },
  ) =>
    request<Deployment>(`${orgPath(org)}/workflows/${wf}/deployments`, {
      method: "POST",
      ...json(body),
    }),
  compare: (org: string, wf: string, base: number, target: number) =>
    request<Record<string, string[]>>(
      `${orgPath(org)}/workflows/${wf}/compare?base=${base}&target=${target}`,
    ),
};

export type OpsOverview = {
  organization: {
    window_hours: number;
    executions: { status: string; n: number; avg_ms: number | null; p95_ms: number | null }[];
    queue: { state: string; n: number }[];
    nodes: {
      node_type: string;
      runs: number;
      failed: number;
      retried: number;
      p50_ms: number | null;
      p95_ms: number | null;
    }[];
    errors: { code: string | null; n: number; last_at: string }[];
    recent_failures: {
      id: string;
      workflow_id: string;
      status: string;
      error: { code?: string; message?: string; node_id?: string } | null;
      finished_at: string | null;
    }[];
    ai: { calls: number; errors: number; input_tokens: number; output_tokens: number };
    pending_approvals: number;
    security_events: {
      actor: string;
      action: string;
      resource_type: string;
      resource_id: string | null;
      created_at: string;
    }[];
  };
  platform: {
    workers: {
      id: string;
      hostname: string;
      pid: number;
      concurrency: number;
      active_steps: number;
      rss_bytes: number;
      cpu_seconds: number;
      started_at: string;
      last_seen_at: string;
      stopped_at: string | null;
      live: boolean;
    }[];
    queue: { state: string; n: number; oldest_ready_s: number | null }[];
    database_connections: { active: number; total: number; max: number };
  };
  api_process: { rss_bytes: number; cpu_seconds: number };
};

export const ops = {
  overview: (org: string, hours: number) =>
    request<OpsOverview>(`${orgPath(org)}/operations?hours=${hours}`),
};

export type Metric =
  "workflows" | "executions_per_month" | "members" | "agents" | "ai_tokens_per_month";

export type Usage = {
  plan: { id: string; label: string; history_days: number | null; running_steps: number | null };
  period_start: string;
  billing: { provider: string | null; status: string };
  metrics: Record<Metric, { used: number; limit: number | null; ratio: number | null }>;
  alerts: Metric[];
  by_workflow: { id: string; name: string; executions: number; failed: number }[];
  by_agent: { name: string | null; calls: number; input_tokens: number; output_tokens: number }[];
  activation: Record<string, boolean>;
};

export type Template = {
  id: string;
  name: string;
  category: string;
  description: string;
  requirements: string[];
};

export const billing = {
  usage: (org: string) => request<Usage>(`${orgPath(org)}/usage`),
  templates: () => request<Template[]>("/api/v1/templates"),
  useTemplate: (org: string, id: string) =>
    request<WorkflowDetail>(`${orgPath(org)}/workflows/from-template/${id}`, { method: "POST" }),
};
