// Typed client for the ORBIT API. Mirrors the Pydantic schemas in apps/api/src/orbit.

export type ComponentStatus = { status: "ok" | "error"; detail: string | null };
export type Health = {
  status: "ok" | "degraded";
  version: string;
  components: Record<string, ComponentStatus>;
};

export type Organization = { id: string; name: string; slug: string; created_at: string };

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
};

export type WorkflowSummary = {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
  latest_published_version: number | null;
  has_draft: boolean;
};
export type VersionSummary = {
  version: number;
  state: "draft" | "published";
  created_at: string;
  published_at: string | null;
};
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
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
    request<VersionSummary>(`/api/v1/organizations/${org}/workflows/${id}/publish`, {
      method: "POST",
    }),
};
