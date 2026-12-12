import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Menu, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { api } from "../lib/api";
import { rememberOrganization, useRequiredOrganization } from "../lib/organization";
import { FOOTER_NAV, NAV, type NavItem } from "./navigation";
import { OrbitMark } from "./OrbitMark";
import { OrganizationSwitcher } from "./OrganizationSwitcher";
import { IconButton } from "./ui/IconButton";
import { Toaster } from "./ui/Toast";

/** Full-bleed routes (builder, inspector) manage their own width and padding. */
export function AppShell({ fullBleed = false }: { fullBleed?: boolean }) {
  const orgId = useRequiredOrganization();
  // Refresh the remembered name/slug, and recover from a stale stored id.
  const org = useQuery({
    queryKey: ["organization", orgId],
    queryFn: () => api.getOrganization(orgId),
  });
  useEffect(() => {
    if (org.data) rememberOrganization(org.data);
  }, [org.data]);

  const drawer = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  useEffect(() => drawer.current?.close(), [location.pathname]);

  return (
    <div className={fullBleed ? "flex h-dvh overflow-hidden" : "flex min-h-dvh"}>
      <aside
        className={`sticky top-0 flex h-dvh w-60 shrink-0 flex-col border-r border-line bg-ink-900 ${fullBleed ? "max-xl:hidden" : "max-md:hidden"}`}
      >
        <SidebarContent />
      </aside>

      <dialog
        ref={drawer}
        aria-label="Navigation"
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] border-r border-line bg-ink-900 p-0 text-fg backdrop:bg-black/60"
      >
        <div className="flex h-full flex-col">
          <div className="flex justify-end p-2">
            <IconButton icon={X} label="Close navigation" onClick={() => drawer.current?.close()} />
          </div>
          <SidebarContent />
        </div>
      </dialog>

      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className={`flex h-12 items-center gap-2 border-b border-line px-3 ${fullBleed ? "xl:hidden" : "md:hidden"}`}
        >
          <IconButton
            icon={Menu}
            label="Open navigation"
            onClick={() => drawer.current?.showModal()}
          />
          <OrbitMark className="size-5" />
          <span className="truncate text-base font-medium">{org.data?.name}</span>
        </header>
        {org.isError ? (
          <StaleOrganization />
        ) : fullBleed ? (
          <main className="flex min-h-0 flex-1 flex-col">
            <Outlet />
          </main>
        ) : (
          <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 md:px-10 md:py-10">
            <Outlet />
          </main>
        )}
      </div>
      <Toaster />
    </div>
  );
}

function SidebarContent() {
  return (
    <>
      <div className="flex items-center gap-2 px-4 pt-4 pb-2">
        <OrbitMark className="size-5" />
        <span className="text-sm font-semibold tracking-[0.2em]">ORBIT</span>
      </div>
      <div className="px-2 pb-2">
        <OrganizationSwitcher />
      </div>
      <nav aria-label="Primary" className="flex flex-1 flex-col gap-5 overflow-y-auto px-2 pt-2">
        {NAV.map((group, i) => (
          <div key={group.label ?? i}>
            {group.label && (
              <p className="mb-1 px-2.5 text-xs font-medium tracking-wider text-fg-subtle uppercase">
                {group.label}
              </p>
            )}
            <ul className="flex flex-col gap-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  <SidebarLink item={item} />
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <ul className="flex flex-col gap-0.5 border-t border-line p-2">
        {FOOTER_NAV.map((item) => (
          <li key={item.to}>
            <SidebarLink item={item} />
          </li>
        ))}
      </ul>
    </>
  );
}

const LINK =
  "relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-base transition-colors duration-150 outline-offset-[-2px]";

function SidebarLink({ item }: { item: NavItem }) {
  const Icon = item.icon;
  if (item.external) {
    return (
      <a
        href={item.to}
        target="_blank"
        rel="noreferrer"
        className={`${LINK} text-fg-muted hover:text-fg`}
      >
        <Icon aria-hidden className="size-4" strokeWidth={1.75} />
        {item.label}
        <ExternalLink aria-hidden className="ml-auto size-3 text-fg-subtle" />
      </a>
    );
  }
  return (
    <NavLink
      to={item.to}
      end={item.end}
      className={({ isActive }) =>
        `${LINK} ${
          isActive
            ? "bg-ink-800 text-fg before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-flare"
            : "text-fg-muted hover:bg-ink-850 hover:text-fg"
        }`
      }
    >
      <Icon aria-hidden className="size-4" strokeWidth={1.75} />
      {item.label}
    </NavLink>
  );
}

function StaleOrganization() {
  return (
    <main className="grid flex-1 place-items-center px-6">
      <div className="max-w-sm text-center">
        <p className="text-md font-medium">This organization is unavailable</p>
        <p className="mt-1 text-base text-fg-muted">
          It may have been removed, or the API is unreachable. Switch to another organization from
          the menu, or check the API status.
        </p>
      </div>
    </main>
  );
}
