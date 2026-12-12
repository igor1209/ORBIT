// Pure conversions between the API's WorkflowDefinition and React Flow state.
import type { Edge, Node } from "@xyflow/react";
import type { WorkflowDefinition } from "../../lib/api";

export type OrbitNodeData = {
  nodeType: string;
  name: string;
  config: Record<string, unknown>;
};
export type OrbitNode = Node<OrbitNodeData, "orbit">;
export type OrbitEdge = Edge;

export function definitionToFlow(def: WorkflowDefinition): {
  nodes: OrbitNode[];
  edges: OrbitEdge[];
} {
  const layout = needsLayout(def) ? layeredLayout(def) : null;
  return {
    nodes: def.nodes.map((n) => ({
      id: n.id,
      type: "orbit",
      position: layout?.get(n.id) ?? { x: n.position.x, y: n.position.y },
      data: { nodeType: n.type, name: n.name, config: n.config },
    })),
    edges: def.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.source_handle,
    })),
  };
}

export function flowToDefinition(nodes: OrbitNode[], edges: OrbitEdge[]): WorkflowDefinition {
  return {
    schema_version: 1,
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.data.nodeType,
      name: n.data.name,
      config: n.data.config,
      position: { x: n.position.x, y: n.position.y },
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      source_handle: e.sourceHandle ?? "out",
    })),
  };
}

/** `data.http_request` → `http_request_3`: first free suffix, always within ^[A-Za-z0-9_-]{1,64}$. */
export function nextId(prefixSource: string, taken: Iterable<string>): string {
  const base =
    (prefixSource.split(".").pop() ?? "").replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 50) || "node";
  const used = new Set(taken);
  let n = 1;
  while (used.has(`${base}_${n}`)) n++;
  return `${base}_${n}`;
}

const COLUMN = 280;
const ROW = 140;

/** Imported or AI-generated definitions often omit positions: every node lands on one spot. */
function needsLayout(def: WorkflowDefinition): boolean {
  const spots = new Set(def.nodes.map((n) => `${n.position.x},${n.position.y}`));
  return def.nodes.length > 1 && spots.size < def.nodes.length;
}

/** Column = longest path from a root; row = order within the column. Cycles fall back to column 0. */
export function layeredLayout(def: WorkflowDefinition): Map<string, { x: number; y: number }> {
  const incoming = new Map(def.nodes.map((n) => [n.id, 0]));
  const outgoing = new Map<string, string[]>(def.nodes.map((n) => [n.id, []]));
  for (const e of def.edges) {
    if (!incoming.has(e.target) || !outgoing.has(e.source)) continue;
    incoming.set(e.target, (incoming.get(e.target) ?? 0) + 1);
    outgoing.get(e.source)?.push(e.target);
  }
  const depth = new Map<string, number>();
  const queue = def.nodes.filter((n) => incoming.get(n.id) === 0).map((n) => n.id);
  queue.forEach((id) => depth.set(id, 0));
  while (queue.length) {
    const id = queue.shift() as string;
    for (const t of outgoing.get(id) ?? []) {
      depth.set(t, Math.max(depth.get(t) ?? 0, (depth.get(id) ?? 0) + 1));
      const left = (incoming.get(t) ?? 1) - 1;
      incoming.set(t, left);
      if (left === 0) queue.push(t);
    }
  }
  const rows = new Map<number, number>();
  const result = new Map<string, { x: number; y: number }>();
  for (const n of def.nodes) {
    const col = depth.get(n.id) ?? 0;
    const row = rows.get(col) ?? 0;
    rows.set(col, row + 1);
    result.set(n.id, { x: col * COLUMN, y: row * ROW });
  }
  return result;
}
