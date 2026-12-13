import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Workflow } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Button } from "../components/ui/Button";
import { DataTable } from "../components/ui/DataTable";
import { EmptyState } from "../components/ui/EmptyState";
import { TemplateGallery } from "../features/billing/TemplateGallery";
import { ErrorNotice, errorMessage } from "../components/ui/ErrorNotice";
import { TextField } from "../components/ui/Field";
import { PageHeader } from "../components/ui/PageHeader";
import { RelativeTime } from "../components/ui/RelativeTime";
import { SkeletonRows } from "../components/ui/Skeleton";
import { Badge } from "../components/ui/StatusDot";
import { toast } from "../components/ui/Toast";
import { api, type WorkflowSummary } from "../lib/api";
import { useRequiredOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function WorkflowLibrary() {
  useTitle("Workflows");
  const orgId = useRequiredOrganization();
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");
  const workflows = useQuery({
    queryKey: ["workflows", orgId],
    queryFn: () => api.listWorkflows(orgId),
  });
  const q = query.trim().toLowerCase();
  const rows = (workflows.data ?? []).filter(
    (w) => !q || w.name.toLowerCase().includes(q) || w.description.toLowerCase().includes(q),
  );

  return (
    <>
      <PageHeader
        title="Workflows"
        description="Versioned automations. Drafts become immutable versions when published."
        actions={
          <Button variant="primary" onClick={() => setCreating(true)} disabled={creating}>
            <Plus aria-hidden className="size-4" />
            New workflow
          </Button>
        }
      />
      {creating && <CreateWorkflow orgId={orgId} onCancel={() => setCreating(false)} />}

      {workflows.isPending ? (
        <SkeletonRows />
      ) : workflows.isError ? (
        <ErrorNotice error={workflows.error} onRetry={() => void workflows.refetch()} />
      ) : workflows.data.length === 0 ? (
        !creating && (
          <EmptyState
            icon={Workflow}
            title="No workflows yet"
            description="A workflow starts with a trigger and connects steps that the engine runs in order."
            action={<Button onClick={() => setCreating(true)}>Create your first workflow</Button>}
          />
        )
      ) : (
        <>
          <label className="relative mb-4 block max-w-xs">
            <span className="sr-only">Search workflows</span>
            <Search aria-hidden className="absolute top-2.5 left-3 size-4 text-fg-subtle" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search workflows"
              className="h-9 w-full rounded-md border border-line bg-ink-900 pr-3 pl-9 text-base placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-flare/70"
            />
          </label>
          {rows.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No matching workflows"
              description={`Nothing matches “${query.trim()}”.`}
              action={<Button onClick={() => setQuery("")}>Clear search</Button>}
            />
          ) : (
            <DataTable<WorkflowSummary>
              caption="Workflows"
              rows={rows}
              rowKey={(w) => w.id}
              rowHref={(w) => `/workflows/${w.id}`}
              columns={[
                {
                  key: "name",
                  header: "Name",
                  cell: (w) => (
                    <span className="block min-w-0">
                      <span className="block truncate font-medium">{w.name}</span>
                      {w.description && (
                        <span className="block truncate text-sm text-fg-muted">
                          {w.description}
                        </span>
                      )}
                    </span>
                  ),
                },
                {
                  key: "status",
                  header: "Status",
                  className: "w-56",
                  cell: (w) => (
                    <span className="flex gap-1.5">
                      {w.latest_published_version !== null && (
                        <Badge tone="ok">Published v{w.latest_published_version}</Badge>
                      )}
                      {w.has_draft && <Badge tone="warn">Draft</Badge>}
                    </span>
                  ),
                },
                {
                  key: "updated",
                  header: "Updated",
                  align: "right",
                  className: "w-32 text-fg-muted max-sm:hidden",
                  cell: (w) => <RelativeTime iso={w.updated_at} />,
                },
              ]}
            />
          )}
        </>
      )}
      <TemplateGallery orgId={orgId} />
    </>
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
      toast.success(`Workflow “${wf.name}” created`);
      void navigate(`/workflows/${wf.id}/edit`);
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
      <div className="flex flex-wrap items-center gap-2 sm:col-span-2">
        <Button variant="primary" type="submit" loading={create.isPending}>
          Create and open builder
        </Button>
        <Button variant="ghost" type="button" onClick={onCancel}>
          Cancel
        </Button>
        {create.isError && (
          <p role="alert" className="text-base text-danger">
            {errorMessage(create.error)}
          </p>
        )}
      </div>
    </form>
  );
}
