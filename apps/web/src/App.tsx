import { createBrowserRouter, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import { useActiveOrganization } from "./lib/organization";
import { Onboarding } from "./pages/Onboarding";
import { Overview } from "./pages/Overview";
import { WorkflowDetail } from "./pages/WorkflowDetail";
import { WorkflowLibrary } from "./pages/WorkflowLibrary";

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Overview /> },
      { path: "workflows", element: <WorkflowLibrary /> },
      { path: "workflows/:workflowId", element: <WorkflowDetail /> },
    ],
  },
]);

export function App() {
  const orgId = useActiveOrganization();
  return orgId ? <RouterProvider router={router} /> : <Onboarding />;
}
