import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, Square } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Button } from "../../components/ui/Button";
import { ConfirmDialog } from "../../components/ui/Dialog";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { JsonView } from "../../components/ui/JsonView";
import { KeyValue } from "../../components/ui/KeyValue";
import { PageHeader } from "../../components/ui/PageHeader";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { Skeleton } from "../../components/ui/Skeleton";
import { StatusDot } from "../../components/ui/StatusDot";
import { Tabs } from "../../components/ui/Tabs";
import { toast } from "../../components/ui/Toast";
import { executions, TERMINAL, type ExecutionDetail, type ExecutionStep } from "../../lib/api";
import { formatDuration } from "../../lib/format";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";
import { StatusBadge, statusLabel, statusTone } from "./status";

const RETRYABLE = new Set(["FAILED", "TIMED_OUT", "CANCELLED"]);

export function ExecutionInspector() {
  const orgId = useRequiredOrganization();
  const { executionId = "" } = useParams<{ executionId: string }>();
  useTitle(`Execution ${executionId.slice(0, 8)}`);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const key = ["execution", orgId, executionId];
  const exec = useQuery({
    queryKey: key,
    queryFn: () => executions.get(orgId, executionId),
    refetchInterval: (q) =>
      q.state.data && !TERMINAL.includes(q.state.data.status) ? 1500 : false,
  });
  const [confirmCancel, setConfirmCancel] = useState(false);

  const cancel = useMutation({
    mutationFn: () => executions.cancel(orgId, executionId),
    onSuccess: (d) => {
      queryClient.setQueryData(key, d);
      setConfirmCancel(false);
      toast.success("Cancellation requested");
    },
    onError: () => setConfirmCancel(false),
  });
  const retry = useMutation({
    mutationFn: () => executions.retry(orgId, executionId),
    onSuccess: (d) => {
      toast.success("Retry started");
      void queryClient.invalidateQueries({ queryKey: ["executions", orgId] });
      void navigate(`/executions/${d.id}`);
    },
  });

  if (exec.isPending) {
    return (
      <div className="grid gap-6" role="status" aria-label="Loading execution">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-24" />
        <Skeleton className="h-64" />
      </div>
    );
  }
  if (exec.isError) return <ErrorNotice error={exec.error} onRetry={() => void exec.refetch()} />;
  const e = exec.data;
  const done = e.steps.filter((s) => s.status === "COMPLETED").length;

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: "Executions", to: "/executions" }]}
        title={<span className="font-mono text-xl">{e.id.slice(0, 8)}</span>}
        meta={<StatusBadge status={e.status} />}
        actions={
          <>
            {!TERMINAL.includes(e.status) && (
              <Button variant="danger" onClick={() => setConfirmCancel(true)}>
                <Square aria-hidden className="size-3.5" />
                Cancel
              </Button>
            )}
            {RETRYABLE.has(e.status) && (
              <Button onClick={() => retry.mutate()} loading={retry.isPending}>
                <RotateCcw aria-hidden className="size-3.5" />
                Retry
              </Button>
            )}
          </>
        }
      />
      {(cancel.isError || retry.isError) && (
        <div className="mb-6">
          <ErrorNotice error={cancel.error ?? retry.error} />
        </div>
      )}
      {e.error && (
        <div role="alert" className="mb-6 rounded-lg border border-danger/30 bg-danger/5 px-5 py-4">
          <p className="text-base font-medium text-danger">{e.error.message}</p>
          <p className="mt-1 font-mono text-xs text-fg-muted">
            {e.error.code}
            {e.error.node_id ? ` · node ${e.error.node_id}` : ""}
          </p>
          {e.diagnosis && (
            <p className="mt-3 text-sm text-fg-muted">
              {e.diagnosis.cause} <span className="text-fg">{e.diagnosis.action}</span>
            </p>
          )}
        </div>
      )}

      <div className="mb-8 rounded-lg border border-line bg-ink-900 p-5">
        <KeyValue
          items={[
            {
              label: "Workflow",
              value: (
                <Link to={`/workflows/${e.workflow_id}`} className="hover:underline">
                  {e.workflow_name} · v{e.workflow_version}
                </Link>
              ),
            },
            { label: "Execution ID", value: e.id, mono: true, copy: e.id },
            { label: "Trigger", value: <span className="capitalize">{e.trigger_type}</span> },
            {
              label: "Started",
              value: e.started_at ? <RelativeTime iso={e.started_at} /> : "—",
            },
            { label: "Duration", value: formatDuration(e.duration_ms) },
            { label: "Steps", value: `${done} of ${e.steps.length} completed` },
            ...(e.retry_of_id
              ? [
                  {
                    label: "Retry of",
                    value: (
                      <Link
                        to={`/executions/${e.retry_of_id}`}
                        className="font-mono hover:underline"
                      >
                        {e.retry_of_id.slice(0, 8)}
                      </Link>
                    ),
                  },
                ]
              : []),
          ]}
        />
      </div>

      <StepExplorer execution={e} />

      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() => cancel.mutate()}
        pending={cancel.isPending}
        destructive
        title="Cancel this execution?"
        description="Running steps stop at their next checkpoint and pending steps never start. External calls already made are not undone."
        confirmLabel="Cancel execution"
      />
    </>
  );
}

type Panel = "input" | "output" | "error";

function StepExplorer({ execution: e }: { execution: ExecutionDetail }) {
  const firstFailed = e.steps.find((s) => s.status === "FAILED");
  const [selectedId, setSelectedId] = useState<string | undefined>(
    firstFailed?.node_id ?? e.steps[0]?.node_id,
  );
  const [panel, setPanel] = useState<Panel>(firstFailed ? "error" : "output");
  const selected = e.steps.find((s) => s.node_id === selectedId) ?? e.steps[0];

  const times = e.steps.flatMap((s) =>
    s.started_at ? [Date.parse(s.started_at), Date.parse(s.finished_at ?? s.started_at)] : [],
  );
  const t0 = Math.min(...times);
  const span = Math.max(1, Math.max(...times) - t0);

  function onKey(ev: React.KeyboardEvent, index: number) {
    const next = ev.key === "ArrowDown" ? index + 1 : ev.key === "ArrowUp" ? index - 1 : null;
    if (next === null) return;
    const step = e.steps[next];
    if (!step) return;
    ev.preventDefault();
    setSelectedId(step.node_id);
    document.getElementById(`step-${step.node_id}`)?.focus();
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
      <section aria-label="Steps">
        <ol className="divide-y divide-line overflow-hidden rounded-lg border border-line">
          {e.steps.map((s, i) => {
            const start = s.started_at ? Date.parse(s.started_at) : null;
            const end = s.finished_at ? Date.parse(s.finished_at) : start;
            const isSel = s.node_id === selected?.node_id;
            return (
              <li key={s.node_id}>
                <button
                  id={`step-${s.node_id}`}
                  onClick={() => setSelectedId(s.node_id)}
                  onKeyDown={(ev) => onKey(ev, i)}
                  aria-current={isSel || undefined}
                  className={`relative w-full px-4 py-3 text-left outline-offset-[-2px] ${isSel ? "bg-ink-800" : "bg-ink-900 hover:bg-ink-850"}`}
                >
                  <span className="flex items-center gap-2.5">
                    <StatusDot tone={statusTone(s.status)} pulse={s.status === "RUNNING"} />
                    <span className="min-w-0 flex-1 truncate text-base">{s.node_name}</span>
                    <span className="text-sm text-fg-muted tabular-nums">
                      {formatDuration(s.duration_ms)}
                    </span>
                  </span>
                  <span className="mt-0.5 flex items-center gap-2 pl-4 font-mono text-xs text-fg-subtle">
                    {s.node_type}
                    {s.attempt > 1 && <span>· attempt {s.attempt}</span>}
                    {s.output_handle && s.output_handle !== "out" && (
                      <span>· → {s.output_handle}</span>
                    )}
                  </span>
                  {start !== null && times.length > 0 && (
                    <span aria-hidden className="mt-2 ml-4 block h-1 rounded-full bg-ink-950">
                      <span
                        className={`block h-1 rounded-full ${s.status === "FAILED" ? "bg-danger" : "bg-fg-subtle"}`}
                        style={{
                          marginLeft: `${((start - t0) / span) * 100}%`,
                          width: `${Math.max(1.5, (((end ?? start) - start) / span) * 100)}%`,
                        }}
                      />
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ol>
      </section>

      {selected && (
        <section aria-label={`Step ${selected.node_name}`} className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <h2 className="text-md font-medium">{selected.node_name}</h2>
            <span className="text-sm text-fg-muted">{statusLabel(selected.status)}</span>
          </div>
          <StepMeta step={selected} />
          <div className="mt-4">
            <Tabs<Panel>
              label="Step data"
              value={panel}
              onChange={setPanel}
              items={[
                { value: "input", label: "Input" },
                { value: "output", label: "Output" },
                { value: "error", label: "Error", count: selected.error ? 1 : 0 },
              ]}
            />
            <div className="pt-3">
              {panel === "input" && <JsonView label="Input" value={selected.input} />}
              {panel === "output" && <JsonView label="Output" value={selected.output} />}
              {panel === "error" && <JsonView label="Error" value={selected.error} />}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

function StepMeta({ step: s }: { step: ExecutionStep }) {
  return (
    <div className="rounded-lg border border-line bg-ink-900 p-4">
      <KeyValue
        items={[
          { label: "Node", value: s.node_id, mono: true },
          { label: "Attempt", value: `${s.attempt} of ${s.max_attempts}` },
          { label: "Started", value: s.started_at ? <RelativeTime iso={s.started_at} /> : "—" },
          { label: "Duration", value: formatDuration(s.duration_ms) },
        ]}
      />
    </div>
  );
}
