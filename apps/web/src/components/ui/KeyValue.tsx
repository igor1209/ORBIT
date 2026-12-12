import { Copy } from "lucide-react";
import { toast } from "./Toast";

export type KeyValueItem = {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
  copy?: string;
};

export function KeyValue({ items }: { items: KeyValueItem[] }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-base">
      {items.map((item) => (
        <div key={item.label} className="contents">
          <dt className="text-fg-muted">{item.label}</dt>
          <dd className={`flex min-w-0 items-center gap-2 ${item.mono ? "font-mono text-sm" : ""}`}>
            <span className="truncate">{item.value}</span>
            {item.copy && (
              <button
                aria-label={`Copy ${item.label}`}
                className="text-fg-subtle hover:text-fg"
                onClick={() => {
                  void navigator.clipboard
                    .writeText(item.copy ?? "")
                    .then(() => toast.success(`${item.label} copied`));
                }}
              >
                <Copy aria-hidden className="size-3.5" />
              </button>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
