import { useQuery } from "@tanstack/react-query";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { Section } from "../../components/ui/Section";
import { Skeleton } from "../../components/ui/Skeleton";
import { Badge } from "../../components/ui/StatusDot";
import { billing, type Metric } from "../../lib/api";

const LABELS: Record<Metric, string> = {
  workflows: "Workflows",
  executions_per_month: "Runs this month",
  members: "Members",
  agents: "Agents",
  ai_tokens_per_month: "AI tokens this month",
};

const fmt = new Intl.NumberFormat();

export function UsageSection({ orgId }: { orgId: string }) {
  const usage = useQuery({ queryKey: ["usage", orgId], queryFn: () => billing.usage(orgId) });
  return (
    <Section
      title="Plan and usage"
      actions={usage.data && <Badge tone="info">{usage.data.plan.label}</Badge>}
    >
      {usage.isError ? (
        <ErrorNotice error={usage.error} onRetry={() => void usage.refetch()} />
      ) : usage.isPending ? (
        <Skeleton className="h-40" />
      ) : (
        <div className="rounded-lg border border-line bg-ink-900 p-5">
          <ul className="grid gap-4">
            {(Object.keys(LABELS) as Metric[]).map((m) => {
              const { used, limit, ratio } = usage.data.metrics[m];
              const tone =
                (ratio ?? 0) >= 1 ? "bg-danger" : (ratio ?? 0) >= 0.8 ? "bg-warn" : "bg-flare";
              return (
                <li key={m}>
                  <div className="flex justify-between text-sm">
                    <span className="text-fg-muted">{LABELS[m]}</span>
                    <span className="tabular-nums">
                      {fmt.format(used)}
                      <span className="text-fg-subtle">
                        {limit === null ? " · no limit" : ` / ${fmt.format(limit)}`}
                      </span>
                    </span>
                  </div>
                  {limit !== null && (
                    <div
                      className="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-800"
                      role="meter"
                      aria-label={LABELS[m]}
                      aria-valuemin={0}
                      aria-valuemax={limit}
                      aria-valuenow={used}
                    >
                      <div
                        className={`h-full ${tone}`}
                        style={{ width: `${Math.min(100, (ratio ?? 0) * 100)}%` }}
                      />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <p className="mt-5 text-sm text-fg-subtle">
            Limits are enforced by the server. Billing is not connected: plan changes are made by
            the operator of this installation.
          </p>
        </div>
      )}
    </Section>
  );
}
