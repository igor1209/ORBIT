import { describe, expect, it } from "vitest";
import type { WorkflowDefinition } from "../../lib/api";
import { definitionToFlow, flowToDefinition, nextId } from "./convert";
import { useBuilderStore } from "./store";

const DEF: WorkflowDefinition = {
  schema_version: 1,
  nodes: [
    {
      id: "manual_1",
      type: "trigger.manual",
      name: "Start",
      config: {},
      position: { x: 0, y: 0 },
    },
    {
      id: "condition_1",
      type: "logic.condition",
      name: "Is VIP?",
      config: { expression: "x > 1", nested: { a: [1, 2] } },
      position: { x: 250.5, y: -40 },
    },
    {
      id: "http_request_1",
      type: "data.http_request",
      name: "Call API",
      config: { url: "https://example.test", retries: 3, enabled: true },
      position: { x: 500, y: 120 },
    },
  ],
  edges: [
    { id: "edge_1", source: "manual_1", target: "condition_1", source_handle: "out" },
    { id: "edge_2", source: "condition_1", target: "http_request_1", source_handle: "false" },
  ],
};

describe("definition ↔ flow conversion", () => {
  it("round-trips ids, handles, positions and config", () => {
    const { nodes, edges } = definitionToFlow(DEF);
    expect(edges[1]?.sourceHandle).toBe("false");
    expect(flowToDefinition(nodes, edges)).toEqual(DEF);
  });

  it("keeps positions after a React Flow move", () => {
    const { nodes, edges } = definitionToFlow(DEF);
    const moved = nodes.map((n) => (n.id === "manual_1" ? { ...n, position: { x: 7, y: 9 } } : n));
    expect(flowToDefinition(moved, edges).nodes[0]?.position).toEqual({ x: 7, y: 9 });
  });
});

describe("nextId", () => {
  it("uses the type suffix and skips taken ids", () => {
    expect(nextId("data.http_request", [])).toBe("http_request_1");
    expect(nextId("data.http_request", ["http_request_1", "http_request_2"])).toBe(
      "http_request_3",
    );
  });

  it("generates unique, contract-valid ids", () => {
    const taken: string[] = [];
    for (let i = 0; i < 100; i++) taken.push(nextId("logic.condition", taken));
    expect(new Set(taken).size).toBe(100);
    for (const id of [...taken, nextId("weird type!".repeat(20), [])]) {
      expect(id).toMatch(/^[A-Za-z0-9_-]{1,64}$/);
    }
  });
});

describe("builder store", () => {
  it("adds nodes with unique ids and undoes/redoes", () => {
    const st = useBuilderStore.getState();
    st.load("wf", definitionToFlow(DEF), []);
    st.addNode("logic.condition", "Condition", { x: 0, y: 0 });
    let s = useBuilderStore.getState();
    expect(s.nodes.map((n) => n.id)).toContain("condition_2");
    expect(s.dirty).toBe(true);
    s.undo();
    s = useBuilderStore.getState();
    expect(s.nodes).toHaveLength(3);
    s.redo();
    expect(useBuilderStore.getState().nodes).toHaveLength(4);
  });

  it("caps history at 50 and coalesces keyed edits", () => {
    const st = useBuilderStore.getState();
    st.load("wf", definitionToFlow(DEF), []);
    for (let i = 0; i < 10; i++) st.updateNodeData("manual_1", { name: `n${i}` }, "name");
    expect(useBuilderStore.getState().past).toHaveLength(1);
    for (let i = 0; i < 60; i++) st.addNode("logic.delay", "Delay", { x: i, y: 0 });
    expect(useBuilderStore.getState().past).toHaveLength(50);
  });

  it("only clears dirty when the saved revision is current", () => {
    const st = useBuilderStore.getState();
    st.load("wf", definitionToFlow(DEF), []);
    st.addNode("logic.delay", "Delay", { x: 0, y: 0 });
    const rev = useBuilderStore.getState().revision;
    st.addNode("logic.delay", "Delay", { x: 0, y: 0 });
    st.markSaved(rev, []);
    expect(useBuilderStore.getState().dirty).toBe(true);
    st.markSaved(useBuilderStore.getState().revision, []);
    expect(useBuilderStore.getState().dirty).toBe(false);
  });
});

describe("layeredLayout", () => {
  it("spreads nodes that share a position into columns by depth", () => {
    const at0 = { x: 0, y: 0 };
    const def = {
      schema_version: 1 as const,
      nodes: ["t", "a", "b", "m"].map((id) => ({
        id,
        type: "x",
        name: id,
        config: {},
        position: at0,
      })),
      edges: [
        { id: "e1", source: "t", target: "a", source_handle: "out" },
        { id: "e2", source: "t", target: "b", source_handle: "out" },
        { id: "e3", source: "a", target: "m", source_handle: "out" },
        { id: "e4", source: "b", target: "m", source_handle: "out" },
      ],
    };
    const pos = Object.fromEntries(definitionToFlow(def).nodes.map((n) => [n.id, n.position]));
    expect(pos.t).toEqual({ x: 0, y: 0 });
    expect(pos.a?.x).toBe(280);
    expect(pos.b).toEqual({ x: 280, y: 140 });
    expect(pos.m?.x).toBe(560);
  });
});
