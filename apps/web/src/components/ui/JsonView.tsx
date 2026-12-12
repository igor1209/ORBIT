import { Copy } from "lucide-react";
import { toast } from "./Toast";

export function JsonView({ value, label }: { value: unknown; label: string }) {
  const text = value === undefined ? "" : JSON.stringify(value, null, 2);
  if (value === null || value === undefined) {
    return <p className="px-1 py-3 text-base text-fg-subtle">No {label.toLowerCase()}.</p>;
  }
  return (
    <div className="relative">
      <button
        aria-label={`Copy ${label}`}
        onClick={() =>
          void navigator.clipboard.writeText(text).then(() => toast.success(`${label} copied`))
        }
        className="absolute top-2 right-2 rounded-md p-1.5 text-fg-subtle hover:bg-ink-800 hover:text-fg"
      >
        <Copy aria-hidden className="size-3.5" />
      </button>
      <pre
        tabIndex={0}
        aria-label={label}
        className="max-h-[28rem] overflow-auto rounded-md border border-line bg-ink-950 p-3 pr-10 font-mono text-sm leading-relaxed text-fg"
      >
        {text}
      </pre>
    </div>
  );
}
