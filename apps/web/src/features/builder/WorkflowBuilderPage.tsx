import "@xyflow/react/dist/style.css";
import "./builder.css";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Background,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type Connection,
  type NodeTypes,
} from "@xyflow/react";
import { Redo2, Undo2 } from "lucide-react";
import {
  useEffect,
  useEffectEvent,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type DragEvent,
} from "react";
import { Link, useBlocker, useParams } from "react-router";
import { Button } from "../../components/ui/Button";
import { ErrorNotice, errorMessage } from "../../components/ui/ErrorNotice";
import { Badge } from "../../components/ui/StatusDot";
import { api, ApiError, type ValidationIssue, type WorkflowDefinition } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { builderApi, useNodeTypes, type NodeTypeInfo } from "./api";
import { definitionToFlow, flowToDefinition, type OrbitEdge, type OrbitNode } from "./convert";
import { FlowNode } from "./FlowNode";
import { Inspector } from "./Inspector";
import { DRAG_MIME, Palette } from "./Palette";
import { useBuilderStore } from "./store";
import { ValidationPanel } from "./ValidationPanel";

const NODE_TYPES: NodeTypes = { orbit: FlowNode };
const EMPTY: WorkflowDefinition = { schema_version: 1, nodes: [], edges: [] };
// Approximate rendered node size, used to center new nodes and focused issues.
const NODE_W = 224;
const NODE_H = 90;

const WIDE = "(min-width: 1024px)";
function useIsWide() {
  return useSyncExternalStore(
    (cb) => {
      const mq = window.matchMedia(WIDE);
      mq.addEventListener("change", cb);
      return () => mq.removeEventListener("change", cb);
    },
    () => window.matchMedia(WIDE).matches,
  );
}

export function WorkflowBuilderPage() {
  const wide = useIsWide();
  const { workflowId = "" } = useParams<{ workflowId: string }>();
  if (!wide) {
    return (
      <div className="flex min-h-0 flex-1 items-center justify-center p-6">
        <div className="max-w-sm rounded-lg border border-line bg-ink-900 p-5 text-[13px]">
          <h1 className="mb-2 font-medium text-fg">The builder needs a wider screen</h1>
          <p className="mb-4 text-fg-muted">
            Editing workflows needs a window at least 1024px wide. Widen the window, or view the
            workflow read-only on its details page.
          </p>
          <Link to={`/workflows/${workflowId}`} className="font-medium text-fg hover:underline">
            Back to details
          </Link>
        </div>
      </div>
    );
  }
  return (
    <ReactFlowProvider>
      <Builder workflowId={workflowId} />
    </ReactFlowProvider>
  );
}

function Builder({ workflowId }: { workflowId: string }) {
  const orgId = useRequiredOrganization();
  const workflow = useQuery({
    queryKey: ["workflow", orgId, workflowId],
    queryFn: () => api.getWorkflow(orgId, workflowId),
  });
  const nodeTypes = useNodeTypes();
  const latest = workflow.data?.latest_published_version ?? null;
  const needsBase = workflow.data?.draft === null && latest !== null;
  const base = useQuery({
    queryKey: ["workflow-version", orgId, workflowId, latest],
    queryFn: () => builderApi.getVersion(orgId, workflowId, latest ?? 0),
    enabled: needsBase,
  });

  const loadedId = useBuilderStore((s) => s.workflowId);
  const load = useBuilderStore((s) => s.load);
  useEffect(() => {
    if (loadedId === workflowId || !workflow.data || (needsBase && !base.data)) return;
    const def = workflow.data.draft ?? base.data?.definition ?? EMPTY;
    load(workflowId, definitionToFlow(def), workflow.data.draft ? workflow.data.draft_issues : []);
  }, [loadedId, workflowId, workflow.data, needsBase, base.data, load]);
  // Leaving the page discards the in-memory canvas so a later visit reloads from the server.
  useEffect(() => () => useBuilderStore.setState({ workflowId: null }), [workflowId]);

  const failed = [workflow, nodeTypes, base].find((q) => q.isError);
  if (failed) {
    return (
      <div className="p-6">
        <ErrorNotice
          error={failed.error}
          onRetry={() => {
            for (const q of [workflow, nodeTypes, base]) if (q.isError) void q.refetch();
          }}
        />
      </div>
    );
  }
  if (!workflow.data || !nodeTypes.data || loadedId !== workflowId) return <Skeleton />;
  return <Editor orgId={orgId} workflowId={workflowId} nodeTypes={nodeTypes.data} />;
}

function Skeleton() {
  return (
    <div
      className="flex min-h-0 flex-1 flex-col"
      aria-busy="true"
      aria-label="Loading workflow builder"
    >
      <div className="h-12 border-b border-line" />
      <div className="flex min-h-0 flex-1">
        <div className="w-60 animate-pulse border-r border-line bg-ink-900/50" />
        <div className="flex-1" />
        <div className="w-80 animate-pulse border-l border-line bg-ink-900/50" />
      </div>
    </div>
  );
}

function Editor({
  orgId,
  workflowId,
  nodeTypes,
}: {
  orgId: string;
  workflowId: string;
  nodeTypes: NodeTypeInfo[];
}) {
  const queryClient = useQueryClient();
  const detailKey = ["workflow", orgId, workflowId];
  // Already cached by Builder; subscribing keeps the top bar in step with save/publish.
  const workflow = useQuery({
    queryKey: detailKey,
    queryFn: () => api.getWorkflow(orgId, workflowId),
  }).data;

  const s = useBuilderStore();
  const flow = useReactFlow<OrbitNode, OrbitEdge>();
  const canvasRef = useRef<HTMLDivElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [panelOpen, setPanelOpen] = useState(s.issues.length > 0);

  // Frame the graph once, after React Flow has measured the nodes (the `fitView` prop runs earlier).
  const nodesMeasured = useNodesInitialized();
  const framed = useRef(false);
  useEffect(() => {
    if (!nodesMeasured || framed.current) return;
    framed.current = true;
    void flow.fitView({ maxZoom: 1, padding: 0.2 });
  }, [nodesMeasured, flow]);

  const save = useMutation({
    mutationFn: (v: { definition: WorkflowDefinition; revision: number }) =>
      api.saveDraft(orgId, workflowId, v.definition),
    onSuccess: (updated, v) => {
      queryClient.setQueryData(detailKey, updated);
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
      useBuilderStore.getState().markSaved(v.revision, updated.draft_issues);
    },
  });
  function doSave() {
    const st = useBuilderStore.getState();
    if (!st.dirty || save.isPending) return;
    save.mutate({ definition: flowToDefinition(st.nodes, st.edges), revision: st.revision });
  }

  const publish = useMutation({
    mutationFn: () => api.publish(orgId, workflowId),
    onSuccess: () => {
      dialogRef.current?.close();
      void queryClient.invalidateQueries({ queryKey: detailKey });
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
    },
    onError: (err) => {
      dialogRef.current?.close();
      if (err instanceof ApiError && err.code === "definition_invalid") {
        if (Array.isArray(err.details)) s.setIssues(err.details as ValidationIssue[]);
        setPanelOpen(true);
      }
    },
  });

  // Keyboard: save, undo, redo.
  const onKey = useEffectEvent((e: KeyboardEvent) => {
    if (!(e.metaKey || e.ctrlKey)) return;
    const key = e.key.toLowerCase();
    if (key === "s") {
      e.preventDefault();
      doSave();
      return;
    }
    const el = e.target as HTMLElement | null;
    if (el?.closest("input, textarea, select, [contenteditable=true]")) return;
    if (key === "z" && !e.shiftKey) {
      e.preventDefault();
      s.undo();
    } else if ((key === "z" && e.shiftKey) || key === "y") {
      e.preventDefault();
      s.redo();
    }
  });
  useEffect(() => {
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Unsaved-changes guards: tab close/reload and in-app navigation.
  useEffect(() => {
    if (!s.dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [s.dirty]);
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      useBuilderStore.getState().dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    if (window.confirm("You have unsaved changes. Leave the builder and discard them?")) {
      blocker.proceed();
    } else {
      blocker.reset();
    }
  }, [blocker]);

  const issueEdgeIds = useMemo(
    () => new Set(s.issues.flatMap((i) => (i.edge_id ? [i.edge_id] : []))),
    [s.issues],
  );
  const edges = useMemo(
    () =>
      issueEdgeIds.size === 0
        ? s.edges
        : s.edges.map((e) =>
            issueEdgeIds.has(e.id) ? { ...e, className: "orbit-edge-error" } : e,
          ),
    [s.edges, issueEdgeIds],
  );

  const specOf = (nodeId: string) => {
    const node = useBuilderStore.getState().nodes.find((n) => n.id === nodeId);
    return nodeTypes.find((t) => t.type === node?.data.nodeType);
  };
  const isValidConnection = (c: OrbitEdge | Connection) =>
    c.source !== c.target && specOf(c.target)?.accepts_input !== false;

  function addAtCenter(t: NodeTypeInfo) {
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect) return;
    const p = flow.screenToFlowPosition({
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });
    s.addNode(t.type, t.label, { x: p.x - NODE_W / 2, y: p.y - NODE_H / 2 });
  }
  function onDrop(e: DragEvent) {
    const t = nodeTypes.find((n) => n.type === e.dataTransfer.getData(DRAG_MIME));
    if (!t) return;
    e.preventDefault();
    const p = flow.screenToFlowPosition({ x: e.clientX, y: e.clientY });
    s.addNode(t.type, t.label, { x: p.x - NODE_W / 2, y: p.y - 20 });
  }

  function focusIssue(issue: ValidationIssue) {
    const nodes = useBuilderStore.getState().nodes;
    const at = (id: string | undefined) => nodes.find((n) => n.id === id)?.position;
    let point: { x: number; y: number } | undefined;
    if (issue.node_id) {
      s.select({ nodeId: issue.node_id });
      point = at(issue.node_id);
    } else if (issue.edge_id) {
      s.select({ edgeId: issue.edge_id });
      const edge = s.edges.find((e) => e.id === issue.edge_id);
      const a = at(edge?.source);
      const b = at(edge?.target);
      if (a && b) point = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    }
    if (point) {
      void flow.setCenter(point.x + NODE_W / 2, point.y + NODE_H / 2, {
        zoom: Math.max(flow.getZoom(), 0.9),
        duration: 300,
      });
    }
  }

  if (!workflow) return null;
  const maxVersion = Math.max(0, ...workflow.versions.map((v) => v.version));
  const draftVersion =
    workflow.versions.find((v) => v.state === "draft")?.version ?? maxVersion + 1;
  const publishBlocker = s.dirty
    ? "Save your changes before publishing."
    : !workflow.draft
      ? "Nothing to publish. Edit and save to open a draft."
      : s.issues.length > 0
        ? `Fix ${s.issues.length} validation issue${s.issues.length === 1 ? "" : "s"} first.`
        : null;
  const saveState = save.isPending ? "Saving…" : s.dirty ? "Unsaved changes" : "Saved";

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-ink-950">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-4">
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[13px]">
          <Link to="/workflows" className="text-fg-muted hover:text-fg">
            Workflows
          </Link>
          <span aria-hidden className="text-fg-subtle">
            /
          </span>
          <h1 className="truncate font-medium text-fg">{workflow.name}</h1>
        </nav>
        <Badge tone={workflow.draft ? "warn" : "idle"}>
          {workflow.draft
            ? `Draft v${draftVersion}`
            : `No draft — editing creates v${maxVersion + 1}`}
        </Badge>
        <span role="status" className={`text-[12px] ${s.dirty ? "text-warn" : "text-fg-subtle"}`}>
          {saveState}
        </span>
        {save.isError && (
          <span role="alert" className="truncate text-[12px] text-danger">
            Save failed: {errorMessage(save.error)}
          </span>
        )}
        {publish.isError &&
          !(publish.error instanceof ApiError && publish.error.code === "definition_invalid") && (
            <span role="alert" className="truncate text-[12px] text-danger">
              Publish failed: {errorMessage(publish.error)}
            </span>
          )}

        <div className="ml-auto flex shrink-0 items-center gap-1.5">
          <Button
            variant="ghost"
            className="w-9 px-0"
            aria-label="Undo"
            title="Undo (Ctrl/Cmd+Z)"
            disabled={s.past.length === 0}
            onClick={s.undo}
          >
            <Undo2 aria-hidden className="size-4" />
          </Button>
          <Button
            variant="ghost"
            className="w-9 px-0"
            aria-label="Redo"
            title="Redo (Ctrl/Cmd+Shift+Z)"
            disabled={s.future.length === 0}
            onClick={s.redo}
          >
            <Redo2 aria-hidden className="size-4" />
          </Button>
          <Button
            onClick={doSave}
            disabled={!s.dirty || save.isPending}
            title="Save draft (Ctrl/Cmd+S)"
          >
            {save.isPending ? "Saving…" : "Save"}
          </Button>
          {publishBlocker && (
            <span id="publish-reason" className="max-w-56 truncate text-[11px] text-fg-subtle">
              {publishBlocker}
            </span>
          )}
          <Button
            variant="primary"
            disabled={publishBlocker !== null || publish.isPending}
            aria-describedby={publishBlocker ? "publish-reason" : undefined}
            onClick={() => dialogRef.current?.showModal()}
          >
            {publish.isPending ? "Publishing…" : "Publish"}
          </Button>
          <Link
            to={`/workflows/${workflowId}`}
            className="ml-2 text-[12px] text-fg-muted hover:text-fg"
          >
            Back to details
          </Link>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <Palette nodeTypes={nodeTypes} onAdd={addAtCenter} />
        <div className="flex min-w-0 flex-1 flex-col">
          <div ref={canvasRef} className="relative min-h-0 flex-1">
            <ReactFlow<OrbitNode, OrbitEdge>
              className="orbit-flow"
              aria-label="Workflow canvas"
              nodes={s.nodes}
              edges={edges}
              nodeTypes={NODE_TYPES}
              onNodesChange={s.onNodesChange}
              onEdgesChange={s.onEdgesChange}
              onConnect={s.connect}
              isValidConnection={isValidConnection}
              onBeforeDelete={async () => {
                s.checkpoint();
                return true;
              }}
              onNodeDragStart={() => s.checkpoint()}
              onSelectionDragStart={() => s.checkpoint()}
              deleteKeyCode={["Delete", "Backspace"]}
              forceColorMode="dark"
              fitView
              fitViewOptions={{ maxZoom: 1 }}
              minZoom={0.2}
              onDragOver={(e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = "move";
              }}
              onDrop={onDrop}
            >
              <Background gap={20} size={1} />
              <Controls aria-label="Canvas zoom controls" showInteractive={false} />
              <MiniMap pannable zoomable ariaLabel="Workflow overview map" />
              {s.nodes.length === 0 && (
                <Panel position="top-center">
                  <p className="mt-16 rounded-md border border-line bg-ink-900 px-4 py-3 text-[13px] text-fg-muted">
                    Drag a trigger from the palette onto the canvas, or focus it and press Enter.
                  </p>
                </Panel>
              )}
            </ReactFlow>
          </div>
          <ValidationPanel
            open={panelOpen}
            onToggle={() => setPanelOpen((o) => !o)}
            onFocusIssue={focusIssue}
          />
        </div>
        <Inspector nodeTypes={nodeTypes} />
      </div>

      <dialog
        ref={dialogRef}
        aria-labelledby="publish-title"
        className="m-auto w-96 rounded-lg border border-line bg-ink-900 p-5 text-fg backdrop:bg-black/60"
      >
        <h2 id="publish-title" className="mb-2 text-[15px] font-medium">
          Publish v{draftVersion}?
        </h2>
        <p className="mb-5 text-[13px] text-fg-muted">
          This publishes the saved draft with{" "}
          <strong className="font-medium text-fg tabular-nums">{s.nodes.length}</strong> node
          {s.nodes.length === 1 ? "" : "s"} and{" "}
          <strong className="font-medium text-fg tabular-nums">{s.edges.length}</strong> connection
          {s.edges.length === 1 ? "" : "s"}. Published versions cannot be edited.
        </p>
        <div className="flex justify-end gap-2">
          <Button onClick={() => dialogRef.current?.close()}>Cancel</Button>
          <Button variant="primary" disabled={publish.isPending} onClick={() => publish.mutate()}>
            {publish.isPending ? "Publishing…" : `Publish v${draftVersion}`}
          </Button>
        </div>
      </dialog>
    </div>
  );
}
