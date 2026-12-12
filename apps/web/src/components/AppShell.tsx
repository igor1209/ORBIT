import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router";
import { api } from "../lib/api";
import { setActiveOrganization, useRequiredOrganization } from "../lib/organization";
import { OrbitMark } from "./OrbitMark";

// Only modules that exist are listed; the rest arrive with their phase (docs/ROADMAP.md).
const NAV = [
  { to: "/", label: "Overview", end: true },
  { to: "/workflows", label: "Workflows", end: false },
];

export function AppShell() {
  const orgId = useRequiredOrganization();
  const org = useQuery({
    queryKey: ["organization", orgId],
    queryFn: () => api.getOrganization(orgId),
  });

  return (
    <div className="flex min-h-dvh">
      <aside className="sticky top-0 flex h-dvh w-56 shrink-0 flex-col border-r border-line bg-ink-900 max-md:hidden">
        <div className="flex h-14 items-center gap-2.5 px-5">
          <OrbitMark />
          <span className="text-[13px] font-semibold tracking-[0.18em]">ORBIT</span>
        </div>
        <nav aria-label="Primary" className="flex flex-col gap-0.5 px-3 pt-2">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `rounded-md px-2.5 py-1.5 text-[13px] transition-colors duration-150 ${
                  isActive ? "bg-ink-800 text-fg" : "text-fg-muted hover:text-fg"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto border-t border-line px-5 py-4">
          <p className="truncate text-[13px] text-fg">{org.data?.name ?? "—"}</p>
          <p className="truncate font-mono text-[11px] text-fg-subtle">{org.data?.slug}</p>
          <button
            onClick={() => setActiveOrganization(null)}
            className="mt-2 text-[12px] text-fg-muted hover:text-fg"
          >
            Switch organization
          </button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-2.5 border-b border-line px-5 md:hidden">
          <OrbitMark />
          <nav aria-label="Primary" className="flex gap-4 text-[13px]">
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className="text-fg-muted">
                {item.label}
              </NavLink>
            ))}
          </nav>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-10 md:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-[13px] text-fg-muted">{description}</p>}
      </div>
      {actions}
    </div>
  );
}
