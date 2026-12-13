import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Bot, Box, Database, GitBranch, UserCheck, Zap } from "lucide-react";
import { useNodeTypes } from "./api";
import type { OrbitNode } from "./convert";
import { useBuilderStore } from "./store";

export function CategoryIcon({ category }: { category: string | undefined }) {
  const props = { "aria-hidden": true, className: "size-3.5 shrink-0" } as const;
  if (category === "trigger") return <Zap {...props} />;
  if (category === "logic") return <GitBranch {...props} />;
  if (category === "data") return <Database {...props} />;
  if (category === "ai") return <Bot {...props} />;
  if (category === "human") return <UserCheck {...props} />;
  return <Box {...props} />;
}

export function FlowNode({ id, data, selected }: NodeProps<OrbitNode>) {
  const spec = useNodeTypes().data?.find((t) => t.type === data.nodeType);
  const hasIssue = useBuilderStore((s) => s.issues.some((i) => i.node_id === id));
  // Unknown types (catalog drift) keep a default "out" handle so existing edges still render.
  const outputs = spec?.outputs ?? ["out"];
  const border = hasIssue ? "border-danger" : selected ? "border-flare" : "border-line";

  return (
    <div
      className={`w-56 rounded-lg border bg-ink-900 text-left text-fg shadow-[0_1px_2px_rgb(0_0_0/0.4)] ${border}`}
    >
      {spec?.accepts_input !== false && (
        <Handle type="target" position={Position.Left} aria-label="Input" />
      )}
      <div className="flex items-center gap-2 border-b border-line px-3 py-2 text-[11px] text-fg-muted">
        <CategoryIcon category={spec?.category} />
        <span className="truncate">{spec?.label ?? data.nodeType}</span>
        {!spec && <span className="ml-auto text-danger">unknown type</span>}
      </div>
      <div className="truncate px-3 pt-2 text-[13px] font-medium">{data.name}</div>
      <ul className="flex flex-col gap-1 px-3 pt-1 pb-2">
        {outputs.map((out) => (
          <li key={out} className="relative text-right font-mono text-[10px] text-fg-subtle">
            {out}
            <Handle
              type="source"
              position={Position.Right}
              id={out}
              aria-label={`Output ${out}`}
              className="-right-3!"
            />
          </li>
        ))}
      </ul>
    </div>
  );
}
