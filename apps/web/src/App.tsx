import { createBrowserRouter, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import { ExecutionList } from "./features/executions/ExecutionList";
import { useActiveOrganization } from "./lib/organization";
import { NotFound, RouteError } from "./pages/NotFound";
import { Onboarding } from "./pages/Onboarding";
import { Overview } from "./pages/Overview";
import { WorkflowDetail } from "./pages/WorkflowDetail";
import { WorkflowLibrary } from "./pages/WorkflowLibrary";

// Heavy or rarely visited screens load on demand (the builder pulls in React Flow).
function page<M extends Record<string, unknown>>(load: () => Promise<M>, name: keyof M & string) {
  return async () => ({ Component: (await load())[name] as React.ComponentType });
}

const router = createBrowserRouter([
  {
    // Full-bleed workspace: the builder manages its own layout.
    element: <AppShell fullBleed />,
    errorElement: <RouteError />,
    children: [
      {
        path: "workflows/:workflowId/edit",
        lazy: page(() => import("./features/builder/WorkflowBuilderPage"), "WorkflowBuilderPage"),
      },
    ],
  },
  {
    element: <AppShell />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <Overview /> },
      { path: "workflows", element: <WorkflowLibrary /> },
      { path: "workflows/:workflowId", element: <WorkflowDetail /> },
      { path: "executions", element: <ExecutionList /> },
      {
        path: "executions/:executionId",
        lazy: page(() => import("./features/executions/ExecutionInspector"), "ExecutionInspector"),
      },
      { path: "data", lazy: page(() => import("./pages/DataCollections"), "DataCollections") },
      { path: "ai/agents", lazy: page(() => import("./features/ai/AgentsPage"), "AgentsPage") },
      {
        path: "ai/agents/new",
        lazy: page(() => import("./features/ai/AgentEditor"), "AgentEditor"),
      },
      {
        path: "ai/agents/:agentId",
        lazy: page(() => import("./features/ai/AgentEditor"), "AgentEditor"),
      },
      {
        path: "approvals",
        lazy: page(() => import("./features/ai/ApprovalsPage"), "ApprovalsPage"),
      },
      {
        path: "operations",
        lazy: page(() => import("./features/ops/OperationsPage"), "OperationsPage"),
      },
      {
        path: "settings/audit",
        lazy: page(() => import("./features/access/AuditPage"), "AuditPage"),
      },
      { path: "developer/nodes", lazy: page(() => import("./pages/NodeCatalog"), "NodeCatalog") },
      {
        path: "settings/organization",
        lazy: page(() => import("./pages/OrganizationSettings"), "OrganizationSettings"),
      },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

export function App() {
  const orgId = useActiveOrganization();
  return orgId ? <RouterProvider router={router} /> : <Onboarding />;
}
