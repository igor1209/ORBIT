import { ChevronDown, ChevronUp } from "lucide-react";
import type { ValidationIssue } from "../../lib/api";
import { useBuilderStore } from "./store";

export function ValidationPanel({
  open,
  onToggle,
  onFocusIssue,
}: {
  open: boolean;
  onToggle: () => void;
  onFocusIssue: (issue: ValidationIssue) => void;
}) {
  const issues = useBuilderStore((s) => s.issues);
  const dirty = useBuilderStore((s) => s.dirty);
  const Chevron = open ? ChevronDown : ChevronUp;

  return (
    <section aria-label="Validation" className="shrink-0 border-t border-line bg-ink-950">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls="validation-issues"
        className="flex h-9 w-full items-center gap-2 px-4 text-[12px] text-fg-muted hover:text-fg"
      >
        <Chevron aria-hidden className="size-3.5" />
        <span className="font-medium">Validation</span>
        <span className={issues.length ? "text-danger" : "text-ok"}>
          {issues.length ? `${issues.length} issue${issues.length === 1 ? "" : "s"}` : "No issues"}
        </span>
        {dirty && <span className="text-fg-subtle">· from the last save</span>}
      </button>
      {open && (
        <ul id="validation-issues" className="max-h-48 overflow-y-auto border-t border-line py-1">
          {issues.length === 0 && (
            <li className="px-4 py-2 text-[12px] text-fg-subtle">
              The last saved draft has no structural issues.
            </li>
          )}
          {issues.map((issue, i) => {
            const target = issue.node_id
              ? `node ${issue.node_id}`
              : issue.edge_id
                ? `edge ${issue.edge_id}`
                : null;
            const content = (
              <>
                <span className="text-danger">{issue.message}</span>
                {target && <span className="font-mono text-[11px] text-fg-subtle">{target}</span>}
              </>
            );
            return (
              <li key={i}>
                {target ? (
                  <button
                    type="button"
                    onClick={() => onFocusIssue(issue)}
                    aria-label={`${issue.message} — show ${target}`}
                    className="flex w-full items-center gap-3 px-4 py-1.5 text-left text-[12px] hover:bg-ink-850"
                  >
                    {content}
                  </button>
                ) : (
                  <div className="flex items-center gap-3 px-4 py-1.5 text-[12px]">{content}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
