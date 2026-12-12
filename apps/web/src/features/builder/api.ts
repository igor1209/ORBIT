// Builder-only API calls. Same error envelope as lib/api.ts.
import { useQuery } from "@tanstack/react-query";
import { ApiError, type WorkflowDefinition } from "../../lib/api";

/** JSON Schema fragment as emitted by Pydantic's model_json_schema(). */
export type JsonSchema = {
  type?: string | string[];
  title?: string;
  description?: string;
  enum?: unknown[];
  default?: unknown;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  anyOf?: JsonSchema[];
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
};

export type NodeTypeInfo = {
  type: string;
  category: string;
  label: string;
  outputs: string[];
  accepts_input: boolean;
  multi_input: boolean;
  config_schema?: JsonSchema | null;
};

export type VersionDetail = {
  version: number;
  state: "draft" | "published";
  created_at: string;
  published_at: string | null;
  definition: WorkflowDefinition;
};

async function request<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" } });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    if (body && typeof body === "object" && "error" in body) {
      const e = (body as { error: { code: string; message: string; details: unknown } }).error;
      throw new ApiError(res.status, e.code, e.message, e.details);
    }
    throw new ApiError(res.status, "http_error", `Request failed with status ${res.status}`, body);
  }
  return body as T;
}

export const builderApi = {
  nodeTypes: () => request<NodeTypeInfo[]>("/api/v1/node-types"),
  getVersion: (org: string, id: string, version: number) =>
    request<VersionDetail>(`/api/v1/organizations/${org}/workflows/${id}/versions/${version}`),
};

/** Node catalog; static for a given API build. */
export const useNodeTypes = () =>
  useQuery({ queryKey: ["node-types"], queryFn: builderApi.nodeTypes, staleTime: Infinity });
