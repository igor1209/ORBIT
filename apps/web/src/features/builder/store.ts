import type { Connection, EdgeChangeset, NodeChangeset } from "@xyflow/react";
import { create } from "zustand";
import type { ValidationIssue } from "../../lib/api";
import { nextId, type OrbitEdge, type OrbitNode, type OrbitNodeData } from "./convert";

const HISTORY_LIMIT = 50;

type Snapshot = { nodes: OrbitNode[]; edges: OrbitEdge[] };

type BuilderState = {
  workflowId: string | null;
  nodes: OrbitNode[];
  edges: OrbitEdge[];
  issues: ValidationIssue[];
  dirty: boolean;
  /** Bumped on every content edit; a save only clears `dirty` if nothing changed meanwhile. */
  revision: number;
  past: Snapshot[];
  future: Snapshot[];
  lastCheckpointKey: string | null;

  load: (workflowId: string, snapshot: Snapshot, issues: ValidationIssue[]) => void;
  /** Push an undo step. Repeated calls with the same key (e.g. typing in one field) coalesce. */
  checkpoint: (key?: string) => void;
  onNodesChange: (changes: NodeChangeset<OrbitNode>) => void;
  onEdgesChange: (changes: EdgeChangeset<OrbitEdge>) => void;
  connect: (c: Connection) => void;
  addNode: (nodeType: string, label: string, position: { x: number; y: number }) => void;
  updateNodeData: (id: string, patch: Partial<OrbitNodeData>, key: string) => void;
  select: (target: { nodeId?: string; edgeId?: string }) => void;
  undo: () => void;
  redo: () => void;
  markSaved: (revision: number, issues: ValidationIssue[]) => void;
  setIssues: (issues: ValidationIssue[]) => void;
};

const strip = ({ nodes, edges }: Snapshot): Snapshot => ({
  nodes: nodes.map((n) => ({ ...n, selected: false })),
  edges: edges.map((e) => ({ ...e, selected: false })),
});

export const useBuilderStore = create<BuilderState>()((set, get) => {
  const edited = (patch: Partial<BuilderState>) =>
    set((s) => ({ ...patch, dirty: true, revision: s.revision + 1 }));

  return {
    workflowId: null,
    nodes: [],
    edges: [],
    issues: [],
    dirty: false,
    revision: 0,
    past: [],
    future: [],
    lastCheckpointKey: null,

    load: (workflowId, snapshot, issues) =>
      set({
        workflowId,
        ...snapshot,
        issues,
        dirty: false,
        revision: 0,
        past: [],
        future: [],
        lastCheckpointKey: null,
      }),

    checkpoint: (key) => {
      const s = get();
      if (key && key === s.lastCheckpointKey) return;
      set({
        past: [...s.past, strip(s)].slice(-HISTORY_LIMIT),
        future: [],
        lastCheckpointKey: key ?? null,
      });
    },

    onNodesChange: (changes) => {
      const content = changes.toArray().some((c) => c.type !== "select" && c.type !== "dimensions");
      const nodes = changes.applyTo(get().nodes);
      if (content) edited({ nodes });
      else set({ nodes });
    },

    onEdgesChange: (changes) => {
      const content = changes.toArray().some((c) => c.type !== "select");
      const edges = changes.applyTo(get().edges);
      if (content) edited({ edges });
      else set({ edges });
    },

    connect: ({ source, target, sourceHandle }) => {
      get().checkpoint();
      const { edges } = get();
      edited({
        edges: [
          ...edges,
          {
            id: nextId(
              "edge",
              edges.map((e) => e.id),
            ),
            source,
            target,
            sourceHandle: sourceHandle ?? "out",
          },
        ],
      });
    },

    addNode: (nodeType, label, position) => {
      get().checkpoint();
      const { nodes } = get();
      const id = nextId(
        nodeType,
        nodes.map((n) => n.id),
      );
      edited({
        nodes: [
          ...nodes.map((n) => ({ ...n, selected: false })),
          {
            id,
            type: "orbit",
            position,
            selected: true,
            data: { nodeType, name: label, config: {} },
          },
        ],
      });
    },

    updateNodeData: (id, patch, key) => {
      get().checkpoint(`${key}:${id}`);
      edited({
        nodes: get().nodes.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...patch } } : n)),
      });
    },

    select: ({ nodeId, edgeId }) =>
      set((s) => ({
        nodes: s.nodes.map((n) => ({ ...n, selected: n.id === nodeId })),
        edges: s.edges.map((e) => ({ ...e, selected: e.id === edgeId })),
      })),

    undo: () => {
      const s = get();
      const prev = s.past.at(-1);
      if (!prev) return;
      edited({
        ...prev,
        past: s.past.slice(0, -1),
        future: [strip(s), ...s.future].slice(0, HISTORY_LIMIT),
        lastCheckpointKey: null,
      });
    },

    redo: () => {
      const s = get();
      const next = s.future[0];
      if (!next) return;
      edited({
        ...next,
        past: [...s.past, strip(s)].slice(-HISTORY_LIMIT),
        future: s.future.slice(1),
        lastCheckpointKey: null,
      });
    },

    markSaved: (revision, issues) =>
      set((s) => ({ issues, dirty: s.revision === revision ? false : s.dirty })),

    setIssues: (issues) => set({ issues }),
  };
});
