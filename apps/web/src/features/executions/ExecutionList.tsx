import { useInfiniteQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { Button } from "../../components/ui/Button";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { PageHeader } from "../../components/ui/PageHeader";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { Tabs } from "../../components/ui/Tabs";
import { executions, TERMINAL, type ExecutionStatus, type ExecutionSummary } from "../../lib/api";
import { formatDuration } from "../../lib/format";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";
import { StatusBadge } from "./status";

type Filter = "all" | "RUNNING" | "FAILED" | "COMPLETED";
const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "RUNNING", label: "Running" },
  { value: "FAILED", label: "Failed" },
  { value: "COMPLETED", label: "Completed" },
];

export function ExecutionList() {
  useTitle("Executions");
  const orgId = useRequiredOrganization();
  const [params, setParams] = useSearchParams();
  const filter = (FILTERS.find((f) => f.value === params.get("status"))?.value ?? "all") as Filter;
  const workflowId = params.get("workflow") ?? undefined;

  const query = useInfiniteQuery({
    queryKey: ["executions", orgId, filter, workflowId],
    queryFn: ({ pageParam }) =>
      executions.list(orgId, {
        status: filter === "all" ? undefined : (filter as ExecutionStatus),
        workflow_id: workflowId,
        cursor: pageParam,
        limit: 50,
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    // Keep the list live while anything on screen is still running.
    refetchInterval: (q) =>
      q.state.data?.pages.some((p) => p.items.some((e) => !TERMINAL.includes(e.status)))
        ? 3000
        : false,
  });
  const rows = query.data?.pages.flatMap((p) => p.items) ?? [];

  function setFilter(next: Filter) {
    const p = new URLSearchParams(params);
    if (next === "all") p.delete("status");
    else p.set("status", next);
    setParams(p, { replace: true });
  }

  return (
    <>
      <PageHeader
        title="Executions"
        description="Every run of a published workflow version, with per-step inputs, outputs and errors."
        meta={
          workflowId && (
            <Link
              to="/executions"
              className="rounded-full border border-line px-2 py-0.5 text-xs text-fg-muted hover:text-fg"
            >
              Filtered by workflow · clear
            </Link>
          )
        }
      />
      <div className="mb-4">
        <Tabs label="Filter by status" items={FILTERS} value={filter} onChange={setFilter} />
      </div>
      {query.isPending ? (
        <SkeletonRows count={6} />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Activity}
          title={filter === "all" ? "No executions yet" : "No executions match this filter"}
          description={
            filter === "all"
              ? "Publish a workflow with a Manual Trigger and run it from its page."
              : "Try another status."
          }
          action={
            filter === "all" ? (
              <Link to="/workflows">
                <Button tabIndex={-1}>Go to workflows</Button>
              </Link>
            ) : (
              <Button onClick={() => setFilter("all")}>Show all</Button>
            )
          }
        />
      ) : (
        <>
          <DataTable<ExecutionSummary>
            caption="Executions"
            rows={rows}
            rowKey={(e) => e.id}
            rowHref={(e) => `/executions/${e.id}`}
            columns={[
              {
                key: "workflow",
                header: "Workflow",
                cell: (e) => (
                  <span className="block min-w-0">
                    <span className="block truncate font-medium">{e.workflow_name}</span>
                    <span className="block truncate font-mono text-xs text-fg-subtle">
                      v{e.workflow_version} · {e.id.slice(0, 8)}
                    </span>
                  </span>
                ),
              },
              {
                key: "status",
                header: "Status",
                className: "w-32",
                cell: (e) => <StatusBadge status={e.status} />,
              },
              {
                key: "trigger",
                header: "Trigger",
                className: "w-24 text-fg-muted capitalize max-md:hidden",
                cell: (e) => e.trigger_type,
              },
              {
                key: "duration",
                header: "Duration",
                align: "right",
                className: "w-24 text-fg-muted",
                cell: (e) => formatDuration(e.duration_ms),
              },
              {
                key: "started",
                header: "Started",
                align: "right",
                className: "w-32 text-fg-muted max-sm:hidden",
                cell: (e) => <RelativeTime iso={e.started_at ?? e.created_at} />,
              },
            ]}
          />
          {query.hasNextPage && (
            <div className="mt-4 flex justify-center">
              <Button onClick={() => void query.fetchNextPage()} loading={query.isFetchingNextPage}>
                Load more
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
