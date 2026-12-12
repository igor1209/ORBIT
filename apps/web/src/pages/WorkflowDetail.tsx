import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { PageHeader } from "../components/AppShell";
import { Button } from "../components/ui/Button";
import { ErrorNotice, errorMessage } from "../components/ui/ErrorNotice";
import { TextArea } from "../components/ui/Field";
import { Badge } from "../components/ui/StatusDot";
import {
  api,
  ApiError,
  type ValidationIssue,
  type WorkflowDefinition,
  type WorkflowDetail as Detail,
} from "../lib/api";
import { relativeTime } from "../lib/format";
import { useRequiredOrganization } from "../lib/organization";

export function WorkflowDetail() {
  const orgId = useRequiredOrganization();
  const { workflowId = "" } = useParams<{ workflowId: string }>();
  const queryClient = useQueryClient();
  const key = ["workflow", orgId, workflowId];
  const workflow = useQuery({
    queryKey: key,
    queryFn: () => api.getWorkflow(orgId, workflowId),
  });

  const publish = useMutation({
    mutationFn: () => api.publish(orgId, workflowId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
    },
  });

  if (workflow.isPending) return <div className="h-60 animate-pulse rounded-lg bg-ink-900" />;
  if (workflow.isError) {
    return <ErrorNotice error={workflow.error} onRetry={() => void workflow.refetch()} />;
  }
  const w = workflow.data;
  const canPublish = w.draft !== null && w.draft_issues.length === 0;

  return (
    <>
      <Link to="/workflows" className="text-[12px] text-fg-muted hover:text-fg">
        ← Workflows
      </Link>
      <div className="mt-3">
        <PageHeader
          title={w.name}
          description={w.description || undefined}
          actions={
            <div className="flex items-center gap-2">
              {w.draft && <DownloadButton workflow={w} />}
              <Button
                variant="primary"
                disabled={!canPublish || publish.isPending}
                onClick={() => publish.mutate()}
                title={canPublish ? undefined : "Fix the draft's errors before publishing"}
              >
                {publish.isPending ? "Publishing…" : "Publish draft"}
              </Button>
            </div>
          }
        />
      </div>
      {publish.isError && (
        <div className="mb-6">
          <ErrorNotice error={publish.error} />
        </div>
      )}

      <div className="grid gap-8 lg:grid-cols-[1fr_16rem]">
        <section aria-labelledby="draft" className="min-w-0">
          <h2 id="draft" className="mb-3 text-[12px] font-medium text-fg-muted">
            Draft
          </h2>
          {w.draft ? (
            <DraftPanel workflow={w} draft={w.draft} />
          ) : (
            <p className="rounded-lg border border-line bg-ink-900 px-5 py-4 text-[13px] text-fg-muted">
              No open draft. Saving a definition opens version{" "}
              {Math.max(0, ...w.versions.map((v) => v.version)) + 1}.
            </p>
          )}
          <ImportDefinition orgId={orgId} workflow={w} />
        </section>

        <section aria-labelledby="versions">
          <h2 id="versions" className="mb-3 text-[12px] font-medium text-fg-muted">
            Versions
          </h2>
          <ol className="flex flex-col gap-px overflow-hidden rounded-lg border border-line bg-line">
            {[...w.versions].reverse().map((v) => (
              <li
                key={v.version}
                className="flex items-center justify-between bg-ink-900 px-4 py-3"
              >
                <span className="font-mono text-[13px]">v{v.version}</span>
                <span className="flex items-center gap-2">
                  <span className="text-[11px] text-fg-subtle">
                    {relativeTime(v.published_at ?? v.created_at)}
                  </span>
                  <Badge tone={v.state === "published" ? "ok" : "warn"}>{v.state}</Badge>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </>
  );
}

function DraftPanel({ workflow: w, draft }: { workflow: Detail; draft: WorkflowDefinition }) {
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-ink-900">
      <div className="flex gap-6 border-b border-line px-5 py-3 text-[12px] text-fg-muted">
        <span>
          <strong className="font-medium text-fg tabular-nums">{draft.nodes.length}</strong> nodes
        </span>
        <span>
          <strong className="font-medium text-fg tabular-nums">{draft.edges.length}</strong>{" "}
          connections
        </span>
      </div>
      <IssueList issues={w.draft_issues} />
      {draft.nodes.length > 0 && (
        <ul className="divide-y divide-line">
          {draft.nodes.map((n) => (
            <li key={n.id} className="flex items-center justify-between gap-4 px-5 py-2.5">
              <span className="truncate text-[13px]">{n.name}</span>
              <span className="shrink-0 font-mono text-[11px] text-fg-subtle">{n.type}</span>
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
      <p className="border-b border-line px-5 py-3 text-[13px] text-ok">
        Structure is valid. Ready to publish.
      </p>
    );
  }
  return (
    <ul className="border-b border-line bg-danger/5 px-5 py-3" aria-label="Validation errors">
      {issues.map((i, n) => (
        <li key={n} className="py-0.5 text-[13px]">
          <span className="text-danger">{i.message}</span>
          {(i.node_id ?? i.edge_id) && (
            <span className="ml-2 font-mono text-[11px] text-fg-subtle">
              {i.node_id ? `node ${i.node_id}` : `edge ${i.edge_id}`}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function ImportDefinition({ orgId, workflow }: { orgId: string; workflow: Detail }) {
  const [text, setText] = useState("");
  const [parseError, setParseError] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (definition: unknown) => api.saveDraft(orgId, workflow.id, definition),
    onSuccess: (updated) => {
      queryClient.setQueryData(["workflow", orgId, workflow.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
      setText("");
    },
  });

  function submit() {
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch {
      setParseError("This is not valid JSON.");
      return;
    }
    setParseError(null);
    save.mutate(parsed);
  }

  const serverError =
    save.error instanceof ApiError && save.error.status === 422
      ? "The definition does not match schema_version 1."
      : save.isError
        ? errorMessage(save.error)
        : null;

  return (
    <details className="group mt-6 rounded-lg border border-line bg-ink-900">
      <summary className="cursor-pointer list-none px-5 py-3 text-[13px] text-fg-muted hover:text-fg">
        Import definition JSON
        <span className="ml-2 text-fg-subtle">
          — replaces the draft. The visual editor arrives in Phase 3.
        </span>
      </summary>
      <div className="flex flex-col gap-3 border-t border-line p-5">
        <TextArea
          label="Workflow definition"
          rows={10}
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
          <Button disabled={!text.trim() || save.isPending} onClick={submit}>
            {save.isPending ? "Saving…" : "Save as draft"}
          </Button>
        </div>
      </div>
    </details>
  );
}

function DownloadButton({ workflow }: { workflow: Detail }) {
  function download() {
    const blob = new Blob([JSON.stringify(workflow.draft, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${workflow.name.replace(/[^\w-]+/g, "_")}.orbit.json`;
    a.click();
    URL.revokeObjectURL(url);
  }
  return <Button onClick={download}>Export draft</Button>;
}
