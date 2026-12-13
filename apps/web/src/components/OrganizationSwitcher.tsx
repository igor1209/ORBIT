import { useQuery } from "@tanstack/react-query";
import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { setActiveOrganization, useRequiredOrganization } from "../lib/organization";

/** Menu-button pattern: arrow keys move, Esc closes and returns focus. */
export function OrganizationSwitcher() {
  const activeId = useRequiredOrganization();
  const known =
    useQuery({ queryKey: ["organizations"], queryFn: api.listOrganizations }).data ?? [];
  const active = known.find((o) => o.id === activeId);
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    menuRef.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    const onPointer = (e: PointerEvent) => {
      if (!menuRef.current?.contains(e.target as Node) && e.target !== buttonRef.current) {
        setOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  function close() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function onMenuKey(e: React.KeyboardEvent) {
    const items = [...(menuRef.current?.querySelectorAll<HTMLElement>("[role=menuitem]") ?? [])];
    const i = items.indexOf(document.activeElement as HTMLElement);
    if (e.key === "Escape") close();
    else if (e.key === "ArrowDown") items[(i + 1) % items.length]?.focus();
    else if (e.key === "ArrowUp") items[(i - 1 + items.length) % items.length]?.focus();
    else return;
    e.preventDefault();
  }

  const initial = (active?.name ?? "?").charAt(0).toUpperCase();

  return (
    <div className="relative">
      <button
        ref={buttonRef}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left hover:bg-ink-800"
      >
        <span className="grid size-6 shrink-0 place-items-center rounded-md bg-flare/15 text-sm font-semibold text-flare">
          {initial}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-base font-medium">
            {active?.name ?? "Organization"}
          </span>
        </span>
        <ChevronsUpDown aria-hidden className="size-3.5 text-fg-subtle" />
      </button>
      {open && (
        <div
          ref={menuRef}
          role="menu"
          aria-label="Organizations"
          onKeyDown={onMenuKey}
          className="absolute inset-x-0 top-full z-50 mt-1 rounded-lg border border-line-strong bg-ink-800 p-1 shadow-overlay"
        >
          {known.map((o) => (
            <button
              key={o.id}
              role="menuitem"
              onClick={() => {
                setActiveOrganization(o.id);
                close();
              }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-base hover:bg-ink-850 focus:bg-ink-850"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate">{o.name}</span>
                <span className="block truncate font-mono text-xs text-fg-subtle">{o.slug}</span>
              </span>
              {o.id === activeId && <Check aria-hidden className="size-3.5 text-flare" />}
            </button>
          ))}
          <div className="my-1 border-t border-line" />
          <button
            role="menuitem"
            onClick={() => setActiveOrganization(null)}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-base text-fg-muted hover:bg-ink-850 hover:text-fg focus:bg-ink-850"
          >
            <Plus aria-hidden className="size-3.5" />
            All organizations
          </button>
        </div>
      )}
    </div>
  );
}
