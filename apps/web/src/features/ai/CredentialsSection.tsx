import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { ConfirmDialog } from "../../components/ui/Dialog";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextField } from "../../components/ui/Field";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { Section } from "../../components/ui/Section";
import { ai, type Credential } from "../../lib/api";

/** Secrets go in once and never come back: the API returns names only. */
export function CredentialsSection({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [secret, setSecret] = useState("");
  const [removing, setRemoving] = useState<Credential | null>(null);
  const list = useQuery({ queryKey: ["credentials", orgId], queryFn: () => ai.credentials(orgId) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["credentials", orgId] });
  const add = useMutation({
    mutationFn: () => ai.createCredential(orgId, { name, provider: "anthropic", secret }),
    onSuccess: () => {
      setName("");
      setSecret("");
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => ai.deleteCredential(orgId, id),
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });

  return (
    <Section title="Credentials">
      <div className="grid gap-4 rounded-lg border border-line bg-ink-900 p-5">
        {list.data?.length ? (
          <ul className="divide-y divide-line">
            {list.data.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 py-2 text-base">
                <span>
                  <span className="font-mono">{c.name}</span>{" "}
                  <span className="text-fg-subtle">
                    {c.provider} · <RelativeTime iso={c.created_at} />
                  </span>
                </span>
                <Button size="sm" variant="ghost" onClick={() => setRemoving(c)}>
                  Delete
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-base text-fg-muted">No credentials. Agents need a provider API key.</p>
        )}
        <form
          className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate();
          }}
        >
          <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} required />
          <TextField
            label="Anthropic API key"
            type="password"
            autoComplete="off"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            required
          />
          <Button type="submit" loading={add.isPending}>
            Add credential
          </Button>
        </form>
        <p className="text-xs text-fg-subtle">
          Encrypted with the server key (AES-256-GCM). It is never shown again or written to logs.
        </p>
        {(add.isError || remove.isError) && <ErrorNotice error={add.error ?? remove.error} />}
      </div>
      <ConfirmDialog
        open={removing !== null}
        onClose={() => setRemoving(null)}
        onConfirm={() => removing && remove.mutate(removing.id)}
        title={`Delete credential “${removing?.name ?? ""}”?`}
        description="The encrypted key is erased. Deletion is refused while an agent uses it."
        confirmLabel="Delete credential"
        destructive
        pending={remove.isPending}
      />
    </Section>
  );
}
