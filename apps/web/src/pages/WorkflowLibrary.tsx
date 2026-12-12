import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { PageHeader } from "../components/AppShell";
import { Button } from "../components/ui/Button";
import { ErrorNotice, errorMessage } from "../components/ui/ErrorNotice";
import { TextField } from "../components/ui/Field";
import { Badge } from "../components/ui/StatusDot";
import { api, type WorkflowSummary } from "../lib/api";
import { relativeTime } from "../lib/format";
import { useRequiredOrganization } from "../lib/organization";

export function WorkflowLibrary() {
  const orgId = useRequiredOrganization();
  const [creating, setCreating] = useState(false);
  const workflows = useQuery({
    queryKey: ["workflows", orgId],
    queryFn: () => api.listWorkflows(orgId),
  });

  return (
    <>
      <PageHeader
        title="Workflows"
        description="Versioned automation definitions. Drafts become immutable versions when published."
        actions={
          !creating && (
            <Button variant="primary" onClick={() => setCreating(true)}>
              New workflow
            </Button>
          )
        }
      />
      {creating && <CreateWorkflow orgId={orgId} onCancel={() => setCreating(false)} />}

      {workflows.isPending ? (
        <div className="h-40 animate-pulse rounded-lg border border-line bg-ink-900" />
      ) : workflows.isError ? (
        <ErrorNotice error={workflows.error} onRetry={() => void workflows.refetch()} />
      ) : workflows.data.length === 0 ? (
        !creating && (
          <div className="rounded-lg border border-dashed border-line-strong px-6 py-14 text-center">
            <p className="text-[14px] font-medium">No workflows yet</p>
            <p className="mx-auto mt-1 max-w-sm text-[13px] text-fg-muted">
              A workflow starts with a trigger and connects steps that the engine runs in order.
            </p>
            <Button variant="secondary" className="mt-5" onClick={() => setCreating(true)}>
              Create your first workflow
            </Button>
          </div>
        )
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line">
          {workflows.data.map((w) => (
            <WorkflowRow key={w.id} workflow={w} />
          ))}
        </ul>
      )}
    </>
  );
}

function WorkflowRow({ workflow: w }: { workflow: WorkflowSummary }) {
  return (
    <li>
      <Link
        to={`/workflows/${w.id}`}
        className="flex items-center gap-4 bg-ink-900 px-5 py-3.5 transition-colors duration-150 hover:bg-ink-850"
      >
        <div className="min-w-0 flex-1">
          <p className="truncate text-[14px] font-medium">{w.name}</p>
          {w.description && <p className="truncate text-[12px] text-fg-muted">{w.description}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {w.latest_published_version !== null && (
            <Badge tone="ok">Published v{w.latest_published_version}</Badge>
          )}
          {w.has_draft && <Badge tone="warn">Draft</Badge>}
        </div>
        <span className="w-24 shrink-0 text-right text-[12px] text-fg-subtle max-sm:hidden">
          {relativeTime(w.updated_at)}
        </span>
      </Link>
    </li>
  );
}

function CreateWorkflow({ orgId, onCancel }: { orgId: string; onCancel: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: () => api.createWorkflow(orgId, name.trim(), description.trim()),
    onSuccess: (wf) => {
      void queryClient.invalidateQueries({ queryKey: ["workflows", orgId] });
      void navigate(`/workflows/${wf.id}`);
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <form
      onSubmit={submit}
      className="mb-6 grid gap-4 rounded-lg border border-line bg-ink-900 p-5 sm:grid-cols-2"
    >
      <TextField
        label="Name"
        value={name}
        onChange={(e) => setName(e.target.value)}
        maxLength={200}
        required
        autoFocus
      />
      <TextField
        label="Description"
        hint="Optional"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        maxLength={5000}
      />
      <div className="flex items-center gap-2 sm:col-span-2">
        <Button variant="primary" type="submit" disabled={create.isPending}>
          {create.isPending ? "Creating…" : "Create workflow"}
        </Button>
        <Button variant="ghost" type="button" onClick={onCancel}>
          Cancel
        </Button>
        {create.isError && (
          <p role="alert" className="text-[13px] text-danger">
            {errorMessage(create.error)}
          </p>
        )}
      </div>
    </form>
  );
}
