import { createBrowserRouter, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import { WorkflowBuilderPage } from "./features/builder/WorkflowBuilderPage";
import { ExecutionInspector } from "./features/executions/ExecutionInspector";
import { ExecutionList } from "./features/executions/ExecutionList";
import { useActiveOrganization } from "./lib/organization";
import { AuditPage } from "./features/access/AuditPage";
import { AgentEditor } from "./features/ai/AgentEditor";
import { AgentsPage } from "./features/ai/AgentsPage";
import { ApprovalsPage } from "./features/ai/ApprovalsPage";
import { DataCollections } from "./pages/DataCollections";
import { NodeCatalog } from "./pages/NodeCatalog";
import { NotFound, RouteError } from "./pages/NotFound";
import { Onboarding } from "./pages/Onboarding";
import { OrganizationSettings } from "./pages/OrganizationSettings";
import { Overview } from "./pages/Overview";
import { WorkflowDetail } from "./pages/WorkflowDetail";
import { WorkflowLibrary } from "./pages/WorkflowLibrary";

const router = createBrowserRouter([
  {
    // Full-bleed workspace: the builder manages its own layout.
    element: <AppShell fullBleed />,
    errorElement: <RouteError />,
    children: [{ path: "workflows/:workflowId/edit", element: <WorkflowBuilderPage /> }],
  },
  {
    element: <AppShell />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <Overview /> },
      { path: "workflows", element: <WorkflowLibrary /> },
      { path: "workflows/:workflowId", element: <WorkflowDetail /> },
      { path: "executions", element: <ExecutionList /> },
      { path: "executions/:executionId", element: <ExecutionInspector /> },
      { path: "data", element: <DataCollections /> },
      { path: "ai/agents", element: <AgentsPage /> },
      { path: "ai/agents/new", element: <AgentEditor /> },
      { path: "ai/agents/:agentId", element: <AgentEditor /> },
      { path: "approvals", element: <ApprovalsPage /> },
      { path: "settings/audit", element: <AuditPage /> },
      { path: "developer/nodes", element: <NodeCatalog /> },
      { path: "settings/organization", element: <OrganizationSettings /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

export function App() {
  const orgId = useActiveOrganization();
  return orgId ? <RouterProvider router={router} /> : <Onboarding />;
}
