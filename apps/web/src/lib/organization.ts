import { useSyncExternalStore } from "react";

// shortcut: the active organization and the list of known ones live in localStorage until
// authentication (Phase 2) resolves memberships from the user's session.
const ACTIVE = "orbit.organizationId";
const KNOWN = "orbit.knownOrganizations";
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export type KnownOrganization = { id: string; name: string; slug: string };

let knownCache: { raw: string | null; value: KnownOrganization[] } = { raw: null, value: [] };

function readKnown(): KnownOrganization[] {
  const raw = localStorage.getItem(KNOWN);
  if (raw !== knownCache.raw) {
    let value: KnownOrganization[] = [];
    try {
      const parsed: unknown = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed)) value = parsed as KnownOrganization[];
    } catch {
      value = []; // corrupted entry: start over rather than crash the shell
    }
    knownCache = { raw, value };
  }
  return knownCache.value;
}

/** Remember an organization and make it active. */
export function rememberOrganization(org: KnownOrganization) {
  const others = readKnown().filter((o) => o.id !== org.id);
  localStorage.setItem(KNOWN, JSON.stringify([org, ...others]));
  localStorage.setItem(ACTIVE, org.id);
  emit();
}

export function setActiveOrganization(id: string | null) {
  if (id) localStorage.setItem(ACTIVE, id);
  else localStorage.removeItem(ACTIVE);
  emit();
}

export function forgetOrganization(id: string) {
  localStorage.setItem(KNOWN, JSON.stringify(readKnown().filter((o) => o.id !== id)));
  if (localStorage.getItem(ACTIVE) === id) localStorage.removeItem(ACTIVE);
  emit();
}

export function useActiveOrganization(): string | null {
  return useSyncExternalStore(subscribe, () => localStorage.getItem(ACTIVE));
}

export function useKnownOrganizations(): KnownOrganization[] {
  return useSyncExternalStore(subscribe, readKnown);
}

/** For screens rendered only after onboarding (see App.tsx). */
export function useRequiredOrganization(): string {
  const id = useActiveOrganization();
  if (!id) throw new Error("No active organization");
  return id;
}
