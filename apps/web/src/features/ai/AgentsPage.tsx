import { useQuery } from "@tanstack/react-query";
import { Bot, Plus } from "lucide-react";
import { Link } from "react-router";
import { Button } from "../../components/ui/Button";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { PageHeader } from "../../components/ui/PageHeader";
import { Section } from "../../components/ui/Section";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { Badge } from "../../components/ui/StatusDot";
import { ai, type Agent, type UsageRow } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";

export function AgentsPage() {
  useTitle("Agents");
  const orgId = useRequiredOrganization();
  const agents = useQuery({ queryKey: ["agents", orgId], queryFn: () => ai.agents(orgId) });
  const usage = useQuery({ queryKey: ["ai-usage", orgId], queryFn: () => ai.usage(orgId) });
  const newButton = (
    <Link to="/ai/agents/new">
      <Button variant="primary" tabIndex={-1}>
        <Plus aria-hidden className="size-4" />
        New agent
      </Button>
    </Link>
  );

  return (
    <>
      <PageHeader
        title="Agents"
        description="Models with instructions, authorized tools and limits. Use them in workflows with the AI Agent node."
        actions={newButton}
      />
      <div className="grid gap-10">
        {agents.isPending ? (
          <SkeletonRows count={3} />
        ) : agents.isError ? (
          <ErrorNotice error={agents.error} />
        ) : agents.data.length === 0 ? (
          <EmptyState
            icon={Bot}
            title="No agents yet"
            description="Create an agent, give it a provider credential, then add it to a workflow."
            action={newButton}
          />
        ) : (
          <DataTable<Agent>
            caption="Agents"
            rows={agents.data}
            rowKey={(a) => a.id}
            rowHref={(a) => `/ai/agents/${a.id}`}
            columns={[
              { key: "name", header: "Name", className: "font-mono", cell: (a) => a.name },
              { key: "model", header: "Model", cell: (a) => a.model },
              {
                key: "tools",
                header: "Tools · delegates",
                cell: (a) => [...a.tools, ...a.delegates.map((d) => `→ ${d}`)].join(", ") || "—",
              },
              {
                key: "status",
                header: "Status",
                align: "right",
                cell: (a) =>
                  a.status === "paused" ? (
                    <Badge tone="idle">paused</Badge>
                  ) : a.ready ? (
                    <Badge tone="ok">ready</Badge>
                  ) : (
                    <Badge tone="warn">needs setup</Badge>
                  ),
              },
            ]}
          />
        )}
        <Section title="Usage · last 30 days">
          {usage.isPending ? (
            <SkeletonRows count={2} />
          ) : usage.isError ? (
            <ErrorNotice error={usage.error} />
          ) : usage.data.length === 0 ? (
            <p className="text-base text-fg-muted">No model calls recorded yet.</p>
          ) : (
            <>
              <DataTable<UsageRow>
                caption="AI usage"
                rows={usage.data}
                rowKey={(u) => `${u.agent ?? "-"}:${u.model}`}
                columns={[
                  { key: "agent", header: "Agent", cell: (u) => u.agent ?? "deleted agent" },
                  { key: "model", header: "Model", cell: (u) => u.model },
                  { key: "calls", header: "Calls", align: "right", cell: (u) => u.calls },
                  { key: "errors", header: "Errors", align: "right", cell: (u) => u.errors },
                  {
                    key: "tokens",
                    header: "Tokens in / out",
                    align: "right",
                    cell: (u) =>
                      `${u.input_tokens.toLocaleString()} / ${u.output_tokens.toLocaleString()}`,
                  },
                  {
                    key: "latency",
                    header: "Avg latency",
                    align: "right",
                    cell: (u) => `${u.avg_latency_ms} ms`,
                  },
                  {
                    key: "cost",
                    header: "Est. cost",
                    align: "right",
                    cell: (u) =>
                      u.estimated_cost_usd === null
                        ? "unavailable"
                        : `$${u.estimated_cost_usd.toFixed(4)}`,
                  },
                ]}
              />
              <p className="mt-2 text-xs text-fg-subtle">
                Tokens are as reported by the provider. Cost is an estimate from list prices, not an
                invoice.
              </p>
            </>
          )}
        </Section>
      </div>
    </>
  );
}
