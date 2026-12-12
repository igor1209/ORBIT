import { useQuery } from "@tanstack/react-query";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { Section } from "../components/ui/Section";
import { SkeletonRows } from "../components/ui/Skeleton";
import { Badge } from "../components/ui/StatusDot";
import { api, type NodeType } from "../lib/api";
import { useTitle } from "../lib/useTitle";

const CATEGORIES: { key: NodeType["category"]; title: string }[] = [
  { key: "trigger", title: "Triggers" },
  { key: "logic", title: "Logic" },
  { key: "data", title: "Data" },
];

export function NodeCatalog() {
  useTitle("Node catalog");
  const types = useQuery({ queryKey: ["node-types"], queryFn: api.nodeTypes, staleTime: 60_000 });

  return (
    <>
      <PageHeader
        title="Node catalog"
        description="Every node type the definition validator and execution engine understand, with its connection contract."
      />
      {types.isPending ? (
        <SkeletonRows count={6} />
      ) : types.isError ? (
        <ErrorNotice error={types.error} onRetry={() => void types.refetch()} />
      ) : (
        <div className="grid gap-10">
          {CATEGORIES.map((c) => (
            <Section key={c.key} title={c.title}>
              <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line">
                {types.data
                  .filter((t) => t.category === c.key)
                  .map((t) => (
                    <NodeTypeRow key={t.type} node={t} />
                  ))}
              </ul>
            </Section>
          ))}
        </div>
      )}
    </>
  );
}

function NodeTypeRow({ node: t }: { node: NodeType }) {
  const fields = Object.keys(
    (t.config_schema?.properties as Record<string, unknown> | undefined) ?? {},
  );
  return (
    <li className="grid gap-2 bg-ink-900 px-5 py-4 sm:grid-cols-[14rem_1fr_auto] sm:items-center">
      <div>
        <p className="text-base font-medium">{t.label}</p>
        <p className="font-mono text-xs text-fg-subtle">{t.type}</p>
      </div>
      <p className="text-sm text-fg-muted">
        {t.accepts_input ? (t.multi_input ? "Many inputs" : "One input") : "No input"} · outputs{" "}
        {t.outputs.map((o) => (
          <code key={o} className="mx-0.5 rounded-sm bg-ink-800 px-1 font-mono text-xs text-fg">
            {o}
          </code>
        ))}
        {fields.length > 0 && <> · config: {fields.join(", ")}</>}
      </p>
      {t.executable !== undefined && (
        <Badge tone={t.executable ? "ok" : "idle"}>
          {t.executable ? "Executable" : "Not executable yet"}
        </Badge>
      )}
    </li>
  );
}
