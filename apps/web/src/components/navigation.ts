import {
  Activity,
  Bot,
  CheckCircle2,
  BookOpen,
  Boxes,
  Database,
  Gauge,
  LayoutDashboard,
  ScrollText,
  Settings,
  Workflow,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  label: string;
  to: string;
  icon: LucideIcon;
  end?: boolean;
  external?: boolean;
};
export type NavGroup = { label: string | null; items: NavItem[] };

// Only modules that work are listed. New domains join here when they ship (docs/ROADMAP.md).
export const NAV: NavGroup[] = [
  { label: null, items: [{ label: "Overview", to: "/", icon: LayoutDashboard, end: true }] },
  { label: "Build", items: [{ label: "Workflows", to: "/workflows", icon: Workflow }] },
  { label: "Intelligence", items: [{ label: "Agents", to: "/ai/agents", icon: Bot }] },
  {
    label: "Monitor",
    items: [
      { label: "Operations", to: "/operations", icon: Gauge },
      { label: "Executions", to: "/executions", icon: Activity },
      { label: "Approvals", to: "/approvals", icon: CheckCircle2 },
      { label: "Data", to: "/data", icon: Database },
    ],
  },
  {
    label: "Develop",
    items: [
      { label: "Node catalog", to: "/developer/nodes", icon: Boxes },
      { label: "API reference", to: "/docs", icon: BookOpen, external: true },
    ],
  },
];

export const FOOTER_NAV: NavItem[] = [
  { label: "Audit log", to: "/settings/audit", icon: ScrollText },
  { label: "Organization", to: "/settings/organization", icon: Settings },
];
