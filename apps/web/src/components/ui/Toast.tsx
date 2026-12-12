import { CheckCircle2, XCircle } from "lucide-react";
import { useSyncExternalStore } from "react";

type ToastItem = { id: number; tone: "success" | "error"; message: string };

let items: ToastItem[] = [];
let nextId = 1;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

function push(tone: ToastItem["tone"], message: string) {
  const id = nextId++;
  items = [...items, { id, tone, message }];
  emit();
  setTimeout(
    () => {
      items = items.filter((t) => t.id !== id);
      emit();
    },
    tone === "error" ? 8000 : 4000,
  );
}

export const toast = {
  success: (message: string) => push("success", message),
  error: (message: string) => push("error", message),
};

/** Mount once at the app root. Announced politely to screen readers. */
export function Toaster() {
  const current = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => items,
  );
  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed right-4 bottom-4 z-[100] flex flex-col gap-2"
    >
      {current.map((t) => (
        <div
          key={t.id}
          className="pointer-events-auto flex items-center gap-2.5 rounded-lg border border-line-strong bg-ink-800 px-4 py-3 text-base shadow-overlay"
        >
          {t.tone === "success" ? (
            <CheckCircle2 aria-hidden className="size-4 text-ok" />
          ) : (
            <XCircle aria-hidden className="size-4 text-danger" />
          )}
          {t.message}
        </div>
      ))}
    </div>
  );
}
