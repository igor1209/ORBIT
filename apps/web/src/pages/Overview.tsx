import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { PageHeader } from "../components/AppShell";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { StatusDot } from "../components/ui/StatusDot";
import { api } from "../lib/api";
import { useRequiredOrganization } from "../lib/organization";

export function Overview() {
  const orgId = useRequiredOrganization();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 15_000 });
  const workflows = useQuery({
    queryKey: ["workflows", orgId],
    queryFn: () => api.listWorkflows(orgId),
  });

  const list = workflows.data ?? [];
  const published = list.filter((w) => w.latest_published_version !== null).length;

  return (
    <>
      <PageHeader title="Overview" description="State of this ORBIT installation." />

      <section aria-labelledby="system" className="mb-10">
        <h2 id="system" className="mb-3 text-[12px] font-medium text-fg-muted">
          System
        </h2>
        {health.isError ? (
          <ErrorNotice error={health.error} onRetry={() => void health.refetch()} />
        ) : (
          <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3">
            <Stat
              label="API"
              value={health.data ? `v${health.data.version}` : "…"}
              tone={health.data ? "ok" : "idle"}
            />
            {Object.entries(health.data?.components ?? {}).map(([name, c]) => (
              <Stat
                key={name}
                label={name.charAt(0).toUpperCase() + name.slice(1)}
                value={c.status === "ok" ? "Reachable" : `Unreachable (${c.detail ?? "error"})`}
                tone={c.status === "ok" ? "ok" : "danger"}
              />
            ))}
            <Stat label="Execution engine" value="Not built yet — Phase 4" tone="idle" />
          </div>
        )}
      </section>

      <section aria-labelledby="workflows">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 id="workflows" className="text-[12px] font-medium text-fg-muted">
            Workflows
          </h2>
          <Link to="/workflows" className="text-[12px] text-fg-muted hover:text-fg">
            Open library
          </Link>
        </div>
        {workflows.isError ? (
          <ErrorNotice error={workflows.error} onRetry={() => void workflows.refetch()} />
        ) : (
          <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3">
            <Stat label="Total" value={workflows.isPending ? "…" : String(list.length)} />
            <Stat label="Published" value={workflows.isPending ? "…" : String(published)} />
            <Stat
              label="With open draft"
              value={workflows.isPending ? "…" : String(list.filter((w) => w.has_draft).length)}
            />
          </div>
        )}
      </section>
    </>
  );
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "ok" | "danger" | "idle";
}) {
  return (
    <div className="bg-ink-900 px-5 py-4">
      <p className="flex items-center gap-2 text-[12px] text-fg-muted">
        {tone && <StatusDot tone={tone} />}
        {label}
      </p>
      <p className="mt-1.5 text-[15px] font-medium tabular-nums">{value}</p>
    </div>
  );
}
