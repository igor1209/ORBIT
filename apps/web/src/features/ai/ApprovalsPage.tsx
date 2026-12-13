import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextField } from "../../components/ui/Field";
import { JsonView } from "../../components/ui/JsonView";
import { PageHeader } from "../../components/ui/PageHeader";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { Badge } from "../../components/ui/StatusDot";
import { Tabs } from "../../components/ui/Tabs";
import { ai, type Approval } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";

const TONE = { pending: "warn", approved: "ok", rejected: "danger", cancelled: "idle" } as const;

export function ApprovalsPage() {
  useTitle("Approvals");
  const orgId = useRequiredOrganization();
  const [tab, setTab] = useState<"pending" | "all">("pending");
  const list = useQuery({
    queryKey: ["approvals", orgId, tab],
    queryFn: () => ai.approvals(orgId, tab === "pending" ? "pending" : undefined),
    refetchInterval: 5000,
  });
  return (
    <>
      <PageHeader
        title="Approvals"
        description="Workflow steps paused until a person decides. The run continues down the approved or rejected path."
      />
      <div className="mb-4">
        <Tabs
          label="Filter approvals"
          value={tab}
          onChange={setTab}
          items={[
            { value: "pending", label: "Pending" },
            { value: "all", label: "All" },
          ]}
        />
      </div>
      {list.isPending ? (
        <SkeletonRows count={3} />
      ) : list.isError ? (
        <ErrorNotice error={list.error} />
      ) : list.data.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title={tab === "pending" ? "Nothing waiting" : "No approvals yet"}
          description="Add a Request Approval node to a workflow; its runs pause here."
        />
      ) : (
        <ul className="grid gap-3">
          {list.data.map((a) => (
            <ApprovalCard key={a.id} orgId={orgId} approval={a} />
          ))}
        </ul>
      )}
    </>
  );
}

function ApprovalCard({ orgId, approval: a }: { orgId: string; approval: Approval }) {
  const qc = useQueryClient();
  const [comment, setComment] = useState("");
  const decide = useMutation({
    mutationFn: (approve: boolean) => ai.decide(orgId, a.id, approve, comment || null),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["approvals", orgId] }),
  });
  return (
    <li className="grid gap-3 rounded-lg border border-line bg-ink-900 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-md font-medium">{a.title}</p>
        <Badge tone={TONE[a.status]}>{a.status}</Badge>
      </div>
      <p className="text-sm text-fg-muted">
        Step <span className="font-mono">{a.node_id}</span> of{" "}
        <Link className="underline" to={`/executions/${a.execution_id}`}>
          this execution
        </Link>{" "}
        · <RelativeTime iso={a.created_at} />
        {a.comment && <> · “{a.comment}”</>}
      </p>
      {a.details != null && <JsonView label="Details" value={a.details} />}
      {a.status === "pending" && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-60 flex-1">
            <TextField
              label="Comment (optional)"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>
          <Button variant="primary" loading={decide.isPending} onClick={() => decide.mutate(true)}>
            Approve
          </Button>
          <Button variant="danger" disabled={decide.isPending} onClick={() => decide.mutate(false)}>
            Reject
          </Button>
        </div>
      )}
      {decide.isError && <ErrorNotice error={decide.error} />}
    </li>
  );
}
