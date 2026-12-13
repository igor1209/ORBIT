import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { DataTable } from "../../components/ui/DataTable";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { PageHeader } from "../../components/ui/PageHeader";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { Section } from "../../components/ui/Section";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { Badge } from "../../components/ui/StatusDot";
import { Tabs } from "../../components/ui/Tabs";
import { ops, type OpsOverview } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";
import { useState } from "react";

const ms = (v: number | null) =>
  v === null ? "—" : v < 1000 ? `${Math.round(v)} ms` : `${(v / 1000).toFixed(1)} s`;
const mb = (bytes: number) => `${Math.round(bytes / 1024 / 1024)} MB`;
const WINDOWS = [
  { value: "1", label: "1 h" },
  { value: "24", label: "24 h" },
  { value: "168", label: "7 d" },
];

function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "danger" | "warn";
}) {
  const color = tone === "danger" ? "text-danger" : tone === "warn" ? "text-warn" : "";
  return (
    <div className="rounded-lg border border-line bg-ink-900 px-4 py-3">
      <p className="text-xs text-fg-subtle">{label}</p>
      <p className={`mt-1 font-mono text-xl ${color}`}>{value}</p>
      {hint && <p className="mt-0.5 text-xs text-fg-subtle">{hint}</p>}
    </div>
  );
}

/** Live operations view. Every figure comes from /operations, refreshed every 5 seconds. */
export function OperationsPage() {
  useTitle("Operations");
  const orgId = useRequiredOrganization();
  const [hours, setHours] = useState("24");
  const q = useQuery({
    queryKey: ["ops", orgId, hours],
    queryFn: () => ops.overview(orgId, Number(hours)),
    refetchInterval: 5000,
  });
  return (
    <>
      <PageHeader
        title="Operations"
        description="Runs, queue, workers, latency and errors from the live database. Refreshes every 5 seconds. Needs the admin role."
        actions={<Tabs label="Time window" value={hours} onChange={setHours} items={WINDOWS} />}
      />
      {q.isPending ? (
        <SkeletonRows count={6} />
      ) : q.isError ? (
        <ErrorNotice error={q.error} />
      ) : (
        <Body data={q.data} />
      )}
    </>
  );
}

function Body({ data }: { data: OpsOverview }) {
  const o = data.organization;
  const p = data.platform;
  const runs = o.executions.reduce((sum, r) => sum + r.n, 0);
  const failed = o.executions
    .filter((r) => r.status === "FAILED" || r.status === "TIMED_OUT")
    .reduce((s, r) => s + r.n, 0);
  const completed = o.executions.find((r) => r.status === "COMPLETED");
  const queue = Object.fromEntries(o.queue.map((r) => [r.state, r.n]));
  const live = p.workers.filter((w) => w.live);
  const slots = live.reduce((s, w) => s + w.concurrency, 0);
  const busy = live.reduce((s, w) => s + w.active_steps, 0);
  const oldest = p.queue.find((r) => r.state === "QUEUED")?.oldest_ready_s ?? null;
  const failRate = runs ? (failed / runs) * 100 : 0;

  return (
    <div className="grid gap-10">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat
          label={`Runs · ${o.window_hours} h`}
          value={String(runs)}
          hint={`${completed?.n ?? 0} completed`}
        />
        <Stat
          label="Failure rate"
          value={`${failRate.toFixed(1)}%`}
          hint={`${failed} failed or timed out`}
          tone={failRate > 5 ? "danger" : undefined}
        />
        <Stat
          label="p95 run time"
          value={ms(completed?.p95_ms ?? null)}
          hint={`avg ${ms(completed?.avg_ms ?? null)}`}
        />
        <Stat
          label="Queue (your org)"
          value={String((queue.QUEUED ?? 0) + (queue.DELAYED ?? 0))}
          hint={`${queue.RUNNING ?? 0} running · ${queue.WAITING ?? 0} waiting`}
        />
        <Stat
          label="Workers live"
          value={String(live.length)}
          hint={`${busy}/${slots} slots busy`}
          tone={live.length === 0 ? "danger" : slots > 0 && busy / slots > 0.8 ? "warn" : undefined}
        />
        <Stat
          label="Pending approvals"
          value={String(o.pending_approvals)}
          tone={o.pending_approvals ? "warn" : undefined}
        />
      </div>
      {live.length === 0 && (
        <p className="rounded-md border border-danger/40 px-4 py-3 text-base text-danger">
          No worker has reported in the last {Math.round(15)} seconds. Queued steps will not run
          until one starts.
        </p>
      )}
      {oldest !== null && oldest > 60 && (
        <p className="rounded-md border border-warn/40 px-4 py-3 text-base text-warn">
          The oldest ready step has waited {Math.round(oldest)} s: workers are saturated or stuck.
        </p>
      )}

      <Section title="Workers">
        <DataTable
          caption="Workers"
          rows={p.workers}
          rowKey={(w) => w.id}
          columns={[
            { key: "id", header: "Worker", className: "font-mono text-xs", cell: (w) => w.id },
            {
              key: "state",
              header: "State",
              cell: (w) => (
                <Badge tone={w.live ? "ok" : w.stopped_at ? "idle" : "danger"}>
                  {w.live ? "live" : w.stopped_at ? "stopped" : "missing"}
                </Badge>
              ),
            },
            {
              key: "load",
              header: "Busy",
              align: "right",
              cell: (w) => `${w.active_steps}/${w.concurrency}`,
            },
            { key: "mem", header: "Peak memory", align: "right", cell: (w) => mb(w.rss_bytes) },
            { key: "cpu", header: "CPU time", align: "right", cell: (w) => `${w.cpu_seconds} s` },
            {
              key: "seen",
              header: "Last seen",
              align: "right",
              cell: (w) => <RelativeTime iso={w.last_seen_at} />,
            },
          ]}
        />
        <p className="mt-2 text-xs text-fg-subtle">
          Database connections {p.database_connections.active} active /{" "}
          {p.database_connections.total} open / {p.database_connections.max} max · API process peak
          memory {mb(data.api_process.rss_bytes)}, CPU {data.api_process.cpu_seconds} s
        </p>
      </Section>

      <Section title="Node latency and retries">
        {o.nodes.length === 0 ? (
          <p className="text-base text-fg-muted">No steps finished in this window.</p>
        ) : (
          <DataTable
            caption="Per node type"
            rows={o.nodes}
            rowKey={(n) => n.node_type}
            columns={[
              { key: "t", header: "Node type", className: "font-mono", cell: (n) => n.node_type },
              { key: "runs", header: "Runs", align: "right", cell: (n) => n.runs },
              { key: "p50", header: "p50", align: "right", cell: (n) => ms(n.p50_ms) },
              { key: "p95", header: "p95", align: "right", cell: (n) => ms(n.p95_ms) },
              { key: "retried", header: "Retried", align: "right", cell: (n) => n.retried },
              { key: "failed", header: "Failed", align: "right", cell: (n) => n.failed },
            ]}
          />
        )}
      </Section>

      <div className="grid gap-10 lg:grid-cols-2">
        <Section title="Errors">
          {o.errors.length === 0 ? (
            <p className="text-base text-fg-muted">No failed runs in this window.</p>
          ) : (
            <ul className="grid gap-2 text-base">
              {o.errors.map((e) => (
                <li key={e.code ?? "unknown"} className="flex justify-between gap-2">
                  <span className="font-mono">{e.code ?? "unknown"}</span>
                  <span className="text-fg-muted">
                    {e.n} · last <RelativeTime iso={e.last_at} />
                  </span>
                </li>
              ))}
            </ul>
          )}
          {o.recent_failures.length > 0 && (
            <ul className="mt-4 grid gap-1.5 border-t border-line pt-3 text-sm">
              {o.recent_failures.map((f) => (
                <li key={f.id}>
                  <Link className="underline" to={`/executions/${f.id}`}>
                    {f.status.toLowerCase()}
                  </Link>{" "}
                  <span className="text-fg-muted">
                    {f.error?.node_id && <span className="font-mono">{f.error.node_id}: </span>}
                    {f.error?.message}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Access and security changes">
          {o.security_events.length === 0 ? (
            <p className="text-base text-fg-muted">
              No member, key, credential or variable changes in this window.
            </p>
          ) : (
            <ul className="grid gap-1.5 text-sm">
              {o.security_events.map((e, i) => (
                <li key={i}>
                  <span className="font-mono">{e.action}</span>{" "}
                  <span className="text-fg-muted">
                    by {e.actor} · <RelativeTime iso={e.created_at} />
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-sm text-fg-muted">
            AI in this window: {o.ai.calls} calls, {o.ai.errors} errors,{" "}
            {o.ai.input_tokens.toLocaleString()} in / {o.ai.output_tokens.toLocaleString()} out
            tokens.
          </p>
        </Section>
      </div>
    </div>
  );
}
