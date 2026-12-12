import { useSyncExternalStore } from "react";

// shortcut: the active organization lives in localStorage until authentication (Phase 2)
// resolves it from the user's session.
const KEY = "orbit.organizationId";
const listeners = new Set<() => void>();

export function setActiveOrganization(id: string | null) {
  if (id) localStorage.setItem(KEY, id);
  else localStorage.removeItem(KEY);
  listeners.forEach((l) => l());
}

export function useActiveOrganization(): string | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => localStorage.getItem(KEY),
  );
}

/** For screens rendered only after onboarding (see App.tsx). */
export function useRequiredOrganization(): string {
  const id = useActiveOrganization();
  if (!id) throw new Error("No active organization");
  return id;
}
