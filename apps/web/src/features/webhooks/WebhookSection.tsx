import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { ConfirmDialog } from "../../components/ui/Dialog";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { KeyValue } from "../../components/ui/KeyValue";
import { Section } from "../../components/ui/Section";
import { Badge } from "../../components/ui/StatusDot";
import { hooks, type WebhookSecret, type WorkflowDetail } from "../../lib/api";

/** The token is shown once, right after it is issued; the API keeps only its hash. */
export function WebhookSection({ orgId, workflow }: { orgId: string; workflow: WorkflowDetail }) {
  const qc = useQueryClient();
  const [secret, setSecret] = useState<WebhookSecret | null>(null);
  const [confirm, setConfirm] = useState<"rotate" | "disable" | null>(null);
  const done = () => {
    setConfirm(null);
    void qc.invalidateQueries({ queryKey: ["workflow", orgId, workflow.id] });
  };
  const rotate = useMutation({
    mutationFn: () => hooks.rotate(orgId, workflow.id),
    onSuccess: (s) => {
      setSecret(s);
      done();
    },
  });
  const disable = useMutation({
    mutationFn: () => hooks.disable(orgId, workflow.id),
    onSuccess: () => {
      setSecret(null);
      done();
    },
  });
  const url = secret && `${window.location.origin}${secret.path}`;

  return (
    <Section
      title="Webhook"
      actions={
        <Badge tone={workflow.webhook_enabled ? "ok" : "idle"}>
          {workflow.webhook_enabled ? "enabled" : "off"}
        </Badge>
      }
    >
      <div className="grid gap-3 rounded-lg border border-line bg-ink-900 px-4 py-4 text-base">
        {url ? (
          <>
            <KeyValue items={[{ label: "URL", value: url, mono: true, copy: url }]} />
            <p className="text-sm text-warn">
              Copy it now: the token is not shown again. Anyone with it can start this workflow.
            </p>
          </>
        ) : (
          <p className="text-fg-muted">
            {workflow.webhook_enabled
              ? "A URL is active. Generate a new one if you lost it: the old one stops working."
              : "POST JSON to a secret URL to start the published version's Webhook Trigger."}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            loading={rotate.isPending}
            onClick={() => (workflow.webhook_enabled ? setConfirm("rotate") : rotate.mutate())}
          >
            {workflow.webhook_enabled ? "Generate new URL" : "Create URL"}
          </Button>
          {workflow.webhook_enabled && (
            <Button size="sm" variant="ghost" onClick={() => setConfirm("disable")}>
              Disable
            </Button>
          )}
        </div>
        {(rotate.isError || disable.isError) && (
          <ErrorNotice error={rotate.error ?? disable.error} />
        )}
      </div>
      <ConfirmDialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        onConfirm={() => (confirm === "rotate" ? rotate.mutate() : disable.mutate())}
        title={confirm === "rotate" ? "Replace the webhook URL?" : "Disable the webhook?"}
        description="Callers using the current URL will get 404 from now on."
        confirmLabel={confirm === "rotate" ? "Replace URL" : "Disable webhook"}
        destructive
        pending={rotate.isPending || disable.isPending}
      />
    </Section>
  );
}
