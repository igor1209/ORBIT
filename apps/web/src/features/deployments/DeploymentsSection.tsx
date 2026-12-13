import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextField } from "../../components/ui/Field";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { Section } from "../../components/ui/Section";
import { Badge } from "../../components/ui/StatusDot";
import { toast } from "../../components/ui/Toast";
import { access, type Environment, type WorkflowDetail } from "../../lib/api";

const ENVS: Environment[] = ["development", "staging", "production"];
const SELECT =
  "h-9 rounded-md border border-line bg-ink-950 px-2.5 text-base outline-none focus-visible:border-accent";

/** Point environments at published versions. History is append-only; rollback is a deploy. */
export function DeploymentsSection({
  orgId,
  workflow,
}: {
  orgId: string;
  workflow: WorkflowDetail;
}) {
  const qc = useQueryClient();
  const published = workflow.versions.filter((v) => v.state === "published").map((v) => v.version);
  const [environment, setEnvironment] = useState<Environment>("staging");
  const [version, setVersion] = useState<number | null>(published.at(-1) ?? null);
  const [note, setNote] = useState("");
  const history = useQuery({
    queryKey: ["deployments", orgId, workflow.id],
    queryFn: () => access.deployments(orgId, workflow.id),
  });
  const live = Object.fromEntries(
    ENVS.map((env) => [env, history.data?.find((d) => d.environment === env)]),
  );
  const liveVersion = live[environment]?.version ?? null;
  const diff = useQuery({
    queryKey: ["compare", orgId, workflow.id, liveVersion, version],
    queryFn: () => access.compare(orgId, workflow.id, liveVersion ?? 0, version ?? 0),
    enabled: liveVersion !== null && version !== null && liveVersion !== version,
  });
  const deploy = useMutation({
    mutationFn: (v: number) => access.deploy(orgId, workflow.id, { environment, version: v, note }),
    onSuccess: (d) => {
      setNote("");
      toast.success(`v${d.version} is live in ${d.environment}`);
      void qc.invalidateQueries({ queryKey: ["deployments", orgId, workflow.id] });
    },
  });

  return (
    <Section title="Environments">
      <div className="grid gap-4 rounded-lg border border-line bg-ink-900 p-4">
        <dl className="grid grid-cols-3 gap-2 text-sm">
          {ENVS.map((env) => (
            <div key={env}>
              <dt className="text-fg-subtle">{env}</dt>
              <dd className="font-mono">{live[env] ? `v${live[env].version}` : "—"}</dd>
            </div>
          ))}
        </dl>
        {published.length === 0 ? (
          <p className="text-sm text-fg-muted">Publish a version to deploy it.</p>
        ) : (
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (version !== null) deploy.mutate(version);
            }}
          >
            <div className="flex flex-wrap gap-2">
              <label className="grid gap-1 text-[12px] font-medium text-fg-muted">
                Environment
                <select
                  className={SELECT}
                  value={environment}
                  onChange={(e) => setEnvironment(e.target.value as Environment)}
                >
                  {ENVS.map((env) => (
                    <option key={env}>{env}</option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-[12px] font-medium text-fg-muted">
                Version
                <select
                  className={SELECT}
                  value={version ?? ""}
                  onChange={(e) => setVersion(Number(e.target.value))}
                >
                  {[...published].reverse().map((v) => (
                    <option key={v} value={v}>
                      v{v}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {diff.data && (
              <p className="text-xs text-fg-muted">
                Changes from v{live[environment]?.version}:{" "}
                {Object.entries(diff.data)
                  .filter(([, items]) => items.length)
                  .map(([kind, items]) => `${kind.replace("_", " ")} ${items.join(", ")}`)
                  .join(" · ") || "none"}
              </p>
            )}
            <TextField
              label="Note (optional)"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            <div>
              <Button type="submit" loading={deploy.isPending} disabled={version === null}>
                {live[environment] && version !== null && version < live[environment].version
                  ? `Roll back ${environment}`
                  : `Deploy to ${environment}`}
              </Button>
            </div>
            <p className="text-xs text-fg-subtle">
              Production takes versions already deployed to staging, and needs the admin role.
              Running executions keep their version.
            </p>
            {deploy.isError && <ErrorNotice error={deploy.error} />}
          </form>
        )}
        {history.data && history.data.length > 0 && (
          <ol className="grid gap-1.5 border-t border-line pt-3 text-sm">
            {history.data.slice(0, 8).map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-x-2">
                <Badge tone={d.environment === "production" ? "ok" : "info"}>{d.environment}</Badge>
                <span className="font-mono">
                  {d.previous_version ? `v${d.previous_version} → ` : ""}v{d.version}
                </span>
                <span className="text-fg-subtle">
                  {d.deployed_by} · <RelativeTime iso={d.created_at} />
                  {d.note && ` · ${d.note}`}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </Section>
  );
}
