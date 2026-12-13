import { useSyncExternalStore } from "react";

// The organizations you can open come from the API (GET /api/v1/organizations, scoped by the
// browser's API key). Only the active choice lives in this browser.
const ACTIVE = "orbit.organizationId";
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export function setActiveOrganization(id: string | null) {
  if (id) localStorage.setItem(ACTIVE, id);
  else localStorage.removeItem(ACTIVE);
  emit();
}

export function useActiveOrganization(): string | null {
  return useSyncExternalStore(subscribe, () => localStorage.getItem(ACTIVE));
}

/** For screens rendered only after onboarding (see App.tsx). */
export function useRequiredOrganization(): string {
  const id = useActiveOrganization();
  if (!id) throw new Error("No active organization");
  return id;
}
