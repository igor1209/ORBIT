import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Download, PenLine, Play, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Button } from "../components/ui/Button";
import { RunWorkflowDialog } from "../features/executions/RunWorkflowDialog";
import { DeploymentsSection } from "../features/deployments/DeploymentsSection";
import { WebhookSection } from "../features/webhooks/WebhookSection";
import { ConfirmDialog } from "../components/ui/Dialog";
import { ErrorNotice, errorMessage } from "../components/ui/ErrorNotice";
import { TextArea } from "../components/ui/Field";
import { PageHeader } from "../components/ui/PageHeader";
import { RelativeTime } from "../components/ui/RelativeTime";
import { Section } from "../components/ui/Section";
import { Skeleton } from "../components/ui/Skeleton";
import { Badge } from "../components/ui/StatusDot";
import { toast } from "../components/ui/Toast";
import {
  api,
  ApiError,
  type ValidationIssue,
  type WorkflowDefinition,
  type WorkflowDetail as Detail,
} from "../lib/api";
import { downloadJson, safeFilename } from "../lib/download";
import { useRequiredOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function WorkflowDetail() {
  const orgId = useRequiredOrganization();
  const { workflowId = "" } = useParams<{ workflowId: string }>();
  const queryClient = useQueryClient();
  const key = ["workflow", orgId, workflowId];
  const workflow = useQuery({ queryKey: key, queryFn: () => api.getWorkflow(orgId, workflowId) });
  useTitle(workflow.data?.name);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const [viewing, setViewing] = useState<number | null>(null);
  const [running, setRunning] = useState(false);

  const publish = useMutation({
    mutationFn: () => api.publish(orgId, workflowId),
    onSuccess: (v) => {
      setConfirmPublish(false);
      toast.success(`Published version ${v.version}`);
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
    },
    onError: () => setConfirmPublish(false),
  });

  if (workflow.isPending) {
    return (
      <div className="grid gap-6" role="status" aria-label="Loading workflow">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48" />
      </div>
    );
  }
  if (workflow.isError) {
    return <ErrorNotice error={workflow.error} onRetry={() => void workflow.refetch()} />;
  }
  const w = workflow.data;
  const blocked = !w.draft
    ? "There is no open draft to publish."
    : w.draft_issues.length > 0
      ? `Fix ${w.draft_issues.length} validation ${w.draft_issues.length === 1 ? "error" : "errors"} before publishing.`
      : null;
  const nextVersion = Math.max(0, ...w.versions.map((v) => v.version)) + 1;

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: "Workflows", to: "/workflows" }]}
        title={w.name}
        description={w.description || undefined}
        meta={
          <>
            {w.latest_published_version !== null && (
              <Badge tone="ok">Published v{w.latest_published_version}</Badge>
            )}
            {w.has_draft && <Badge tone="warn">Draft v{nextVersion - 1}</Badge>}
          </>
        }
        actions={
          <>
            <Link to={`/executions?workflow=${w.id}`}>
              <Button variant="ghost" tabIndex={-1}>
                <Activity aria-hidden className="size-4" />
                Executions
              </Button>
            </Link>
            <Button
              disabled={w.latest_published_version === null}
              title={
                w.latest_published_version === null ? "Publish a version to run it" : undefined
              }
              onClick={() => setRunning(true)}
            >
              <Play aria-hidden className="size-4" />
              Run
            </Button>
            <Link to={`/workflows/${w.id}/edit`}>
              <Button tabIndex={-1}>
                <PenLine aria-hidden className="size-4" />
                Open builder
              </Button>
            </Link>
            <Button
              variant="primary"
              disabled={blocked !== null}
              onClick={() => setConfirmPublish(true)}
            >
              Publish draft
            </Button>
          </>
        }
      />
      {blocked && w.draft && <p className="-mt-5 mb-6 text-sm text-fg-muted">{blocked}</p>}
      {publish.isError && (
        <div className="mb-6">
          <ErrorNotice error={publish.error} />
        </div>
      )}

      <div className="grid gap-10 lg:grid-cols-[1fr_18rem]">
        <div className="grid min-w-0 content-start gap-10">
          <Section
            title="Draft"
            actions={
              w.draft && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => downloadJson(`${safeFilename(w.name)}.draft.orbit.json`, w.draft)}
                >
                  <Download aria-hidden className="size-3.5" />
                  Export
                </Button>
              )
            }
          >
            {w.draft ? (
              <DefinitionSummary definition={w.draft} issues={w.draft_issues} />
            ) : (
              <p className="rounded-lg border border-line bg-ink-900 px-5 py-4 text-base text-fg-muted">
                No open draft. Editing in the builder or importing a definition opens version{" "}
                {nextVersion}.
              </p>
            )}
          </Section>
          <ImportDefinition orgId={orgId} workflow={w} />
        </div>

        <div className="grid content-start gap-10">
          <Section title="Versions">
            <ol className="divide-y divide-line overflow-hidden rounded-lg border border-line">
              {[...w.versions].reverse().map((v) => (
                <li key={v.version}>
                  <button
                    onClick={() => setViewing(viewing === v.version ? null : v.version)}
                    aria-expanded={viewing === v.version}
                    disabled={v.state === "draft"}
                    className="flex w-full items-center justify-between gap-3 bg-ink-900 px-4 py-3 text-left outline-offset-[-2px] enabled:hover:bg-ink-850"
                  >
                    <span className="font-mono text-base">v{v.version}</span>
                    <span className="flex items-center gap-2">
                      <RelativeTime
                        iso={v.published_at ?? v.created_at}
                        className="text-xs text-fg-subtle"
                      />
                      <Badge tone={v.state === "published" ? "ok" : "warn"}>{v.state}</Badge>
                    </span>
                  </button>
                  {viewing === v.version && (
                    <PublishedVersion orgId={orgId} workflow={w} version={v.version} />
                  )}
                </li>
              ))}
            </ol>
          </Section>
          <DeploymentsSection orgId={orgId} workflow={w} />
          <WebhookSection orgId={orgId} workflow={w} />
        </div>
      </div>

      {w.latest_published_version !== null && (
        <RunWorkflowDialog
          open={running}
          onClose={() => setRunning(false)}
          orgId={orgId}
          workflowId={w.id}
          version={w.latest_published_version}
        />
      )}
      <ConfirmDialog
        open={confirmPublish}
        onClose={() => setConfirmPublish(false)}
        onConfirm={() => publish.mutate()}
        pending={publish.isPending}
        title={`Publish version ${nextVersion - 1}?`}
        description={`Published versions are immutable. “${w.name}” v${nextVersion - 1} with ${w.draft?.nodes.length ?? 0} nodes and ${w.draft?.edges.length ?? 0} connections becomes runnable.`}
        confirmLabel="Publish"
      />
    </>
  );
}

function DefinitionSummary({
  definition,
  issues,
}: {
  definition: WorkflowDefinition;
  issues?: ValidationIssue[];
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-ink-900">
      <div className="flex gap-6 border-b border-line px-5 py-3 text-sm text-fg-muted">
        <span>
          <strong className="font-medium text-fg tabular-nums">{definition.nodes.length}</strong>{" "}
          nodes
        </span>
        <span>
          <strong className="font-medium text-fg tabular-nums">{definition.edges.length}</strong>{" "}
          connections
        </span>
      </div>
      {issues && <IssueList issues={issues} />}
      {definition.nodes.length > 0 && (
        <ul className="divide-y divide-line">
          {definition.nodes.map((n) => (
            <li key={n.id} className="flex items-center justify-between gap-4 px-5 py-2.5">
              <span className="truncate text-base">{n.name}</span>
              <span className="shrink-0 font-mono text-xs text-fg-subtle">{n.type}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function IssueList({ issues }: { issues: ValidationIssue[] }) {
  if (issues.length === 0) {
    return (
      <p className="border-b border-line px-5 py-3 text-base text-ok">
        Structure is valid. Ready to publish.
      </p>
    );
  }
  return (
    <ul className="border-b border-line bg-danger/5 px-5 py-3" aria-label="Validation errors">
      {issues.map((i) => (
        <li
          key={`${i.code}:${i.node_id ?? ""}:${i.edge_id ?? ""}:${i.path ?? ""}`}
          className="py-0.5 text-base"
        >
          <span className="text-danger">{i.message}</span>
          {(i.node_id ?? i.edge_id) && (
            <span className="ml-2 font-mono text-xs text-fg-subtle">
              {i.node_id ? `node ${i.node_id}` : `edge ${i.edge_id}`}
              {i.path ? ` · ${i.path}` : ""}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function PublishedVersion({
  orgId,
  workflow,
  version,
}: {
  orgId: string;
  workflow: Detail;
  version: number;
}) {
  const v = useQuery({
    queryKey: ["workflow-version", orgId, workflow.id, version],
    queryFn: () => api.getVersion(orgId, workflow.id, version),
    staleTime: Infinity, // published versions are immutable
  });
  if (v.isPending) return <Skeleton className="m-3 h-16" />;
  if (v.isError)
    return (
      <div className="p-3">
        <ErrorNotice error={v.error} />
      </div>
    );
  return (
    <div className="grid gap-2 bg-ink-950 p-3">
      <DefinitionSummary definition={v.data.definition} />
      <Button
        size="sm"
        variant="ghost"
        onClick={() =>
          downloadJson(`${safeFilename(workflow.name)}.v${version}.orbit.json`, v.data.definition)
        }
      >
        <Download aria-hidden className="size-3.5" />
        Export v{version}
      </Button>
    </div>
  );
}

function ImportDefinition({ orgId, workflow }: { orgId: string; workflow: Detail }) {
  const [text, setText] = useState("");
  const [parsed, setParsed] = useState<unknown>(null);
  const [parseError, setParseError] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (definition: unknown) => api.saveDraft(orgId, workflow.id, definition),
    onSuccess: (updated) => {
      queryClient.setQueryData(["workflow", orgId, workflow.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
      setText("");
      setParsed(null);
      toast.success("Definition imported as draft");
    },
    onError: () => setParsed(null),
  });

  function review() {
    try {
      setParsed(JSON.parse(text));
      setParseError(null);
    } catch {
      setParseError("This is not valid JSON.");
    }
  }

  const serverError =
    save.error instanceof ApiError && save.error.status === 422
      ? "The definition does not match schema_version 1."
      : save.isError
        ? errorMessage(save.error)
        : null;

  return (
    <Section title="Import definition">
      <div className="flex flex-col gap-3 rounded-lg border border-line bg-ink-900 p-5">
        <TextArea
          label="Workflow definition (JSON)"
          hint="Replaces the current draft. Published versions are not affected."
          rows={6}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setParseError(null);
          }}
          placeholder='{"schema_version": 1, "nodes": [], "edges": []}'
          error={parseError ?? serverError}
          spellCheck={false}
        />
        <div>
          <Button disabled={!text.trim()} onClick={review}>
            <Upload aria-hidden className="size-4" />
            Import as draft
          </Button>
        </div>
      </div>
      <ConfirmDialog
        open={parsed !== null}
        onClose={() => setParsed(null)}
        onConfirm={() => save.mutate(parsed)}
        pending={save.isPending}
        destructive={workflow.draft !== null}
        title="Replace the draft?"
        description={
          workflow.draft
            ? `The current draft (${workflow.draft.nodes.length} nodes) will be overwritten.`
            : "This opens a new draft version."
        }
        confirmLabel={workflow.draft ? "Replace draft" : "Import"}
      />
    </Section>
  );
}
