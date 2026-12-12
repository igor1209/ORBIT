import type { LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";
import { Kbd } from "./Kbd";

/** Square icon-only button. The label is both aria-label and a visible tooltip. */
export function IconButton({
  icon: Icon,
  label,
  shortcut,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: LucideIcon;
  label: string;
  shortcut?: string;
}) {
  return (
    <span className="group/tip relative inline-flex">
      <button
        aria-label={label}
        className={`inline-flex size-8 items-center justify-center rounded-md text-fg-muted transition-colors duration-150 hover:bg-ink-800 hover:text-fg disabled:cursor-not-allowed disabled:opacity-40 ${className}`}
        {...props}
      >
        <Icon aria-hidden className="size-4" strokeWidth={1.75} />
      </button>
      <span
        role="tooltip"
        className="pointer-events-none absolute top-full left-1/2 z-50 mt-1.5 hidden -translate-x-1/2 items-center gap-1.5 rounded-md border border-line bg-ink-800 px-2 py-1 text-sm whitespace-nowrap text-fg shadow-overlay group-focus-within/tip:flex group-hover/tip:flex"
      >
        {label}
        {shortcut && <Kbd>{shortcut}</Kbd>}
      </span>
    </span>
  );
}
