import { useQuery } from "@tanstack/react-query";
import { Workflow } from "lucide-react";
import { Link } from "react-router";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { RelativeTime } from "../components/ui/RelativeTime";
import { Section } from "../components/ui/Section";
import { Skeleton } from "../components/ui/Skeleton";
import { Badge, StatusDot, type Tone } from "../components/ui/StatusDot";
import { ActivationChecklist } from "../features/billing/ActivationChecklist";
import { api } from "../lib/api";
import { useRequiredOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function Overview() {
  useTitle("Overview");
  const orgId = useRequiredOrganization();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 15_000 });
  const workflows = useQuery({
    queryKey: ["workflows", orgId],
    queryFn: () => api.listWorkflows(orgId),
  });
  const list = workflows.data ?? [];

  return (
    <>
      <PageHeader
        title="Overview"
        description="Health of this installation and your automations."
      />

      <div className="grid gap-10">
        <ActivationChecklist orgId={orgId} />
        <Section title="System">
          {health.isError ? (
            <ErrorNotice error={health.error} onRetry={() => void health.refetch()} />
          ) : (
            <StatGrid>
              <Stat label="API" tone={health.data ? "ok" : undefined}>
                {health.data ? `v${health.data.version}` : null}
              </Stat>
              <Stat
                label="Database"
                tone={
                  health.data
                    ? health.data.components.database?.status === "ok"
                      ? "ok"
                      : "danger"
                    : undefined
                }
              >
                {health.data
                  ? health.data.components.database?.status === "ok"
                    ? "Reachable"
                    : "Unreachable"
                  : null}
              </Stat>
              <Stat
                label="Overall"
                tone={health.data?.status === "ok" ? "ok" : health.data ? "warn" : undefined}
              >
                {health.data ? (health.data.status === "ok" ? "Operational" : "Degraded") : null}
              </Stat>
            </StatGrid>
          )}
        </Section>

        <Section
          title="Workflows"
          actions={
            <Link to="/workflows" className="text-sm text-fg-muted hover:text-fg">
              View all
            </Link>
          }
        >
          {workflows.isError ? (
            <ErrorNotice error={workflows.error} onRetry={() => void workflows.refetch()} />
          ) : (
            <>
              <StatGrid>
                <Stat label="Total">{workflows.isPending ? null : String(list.length)}</Stat>
                <Stat label="Published">
                  {workflows.isPending
                    ? null
                    : String(list.filter((w) => w.latest_published_version !== null).length)}
                </Stat>
                <Stat label="With open draft">
                  {workflows.isPending ? null : String(list.filter((w) => w.has_draft).length)}
                </Stat>
              </StatGrid>
              {!workflows.isPending && list.length === 0 && (
                <div className="mt-4">
                  <EmptyState
                    icon={Workflow}
                    title="No workflows yet"
                    description="Create a workflow, connect its steps in the builder and publish a version."
                    action={
                      <Link to="/workflows">
                        <Button variant="primary" tabIndex={-1}>
                          Go to workflows
                        </Button>
                      </Link>
                    }
                  />
                </div>
              )}
              {list.length > 0 && (
                <ul className="mt-4 divide-y divide-line overflow-hidden rounded-lg border border-line">
                  {list.slice(0, 5).map((w) => (
                    <li key={w.id}>
                      <Link
                        to={`/workflows/${w.id}`}
                        className="flex items-center gap-4 bg-ink-900 px-5 py-3 outline-offset-[-2px] hover:bg-ink-850"
                      >
                        <span className="min-w-0 flex-1 truncate text-base font-medium">
                          {w.name}
                        </span>
                        {w.latest_published_version !== null && (
                          <Badge tone="ok">v{w.latest_published_version}</Badge>
                        )}
                        <RelativeTime
                          iso={w.updated_at}
                          className="w-24 text-right text-sm text-fg-subtle"
                        />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </Section>
      </div>
    </>
  );
}

function StatGrid({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid divide-line overflow-hidden rounded-lg border border-line bg-ink-900 max-sm:divide-y sm:grid-cols-3 sm:divide-x">
      {children}
    </div>
  );
}

function Stat({
  label,
  tone,
  children,
}: {
  label: string;
  tone?: Tone;
  children: React.ReactNode;
}) {
  return (
    <div className="px-5 py-4">
      <p className="flex items-center gap-2 text-sm text-fg-muted">
        {tone && <StatusDot tone={tone} />}
        {label}
      </p>
      <div className="mt-1.5 h-6 text-lg font-medium tabular-nums">
        {children ?? <Skeleton className="h-5 w-20" />}
      </div>
    </div>
  );
}
