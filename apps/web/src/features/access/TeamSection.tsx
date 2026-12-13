import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextField } from "../../components/ui/Field";
import { toast } from "../../components/ui/Toast";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { Section } from "../../components/ui/Section";
import { Badge } from "../../components/ui/StatusDot";
import { access, ROLES, type Member, type Role } from "../../lib/api";

const SELECT =
  "h-9 rounded-md border border-line bg-ink-950 px-2.5 text-base outline-none focus-visible:border-accent";

function RoleSelect({
  value,
  onChange,
  label,
}: {
  value: Role;
  onChange: (r: Role) => void;
  label: string;
}) {
  return (
    <select
      aria-label={label}
      className={SELECT}
      value={value}
      onChange={(e) => onChange(e.target.value as Role)}
    >
      {ROLES.map((r) => (
        <option key={r}>{r}</option>
      ))}
    </select>
  );
}

/** Members, their roles and API keys. Every rule is enforced by the API; this only calls it. */
export function TeamSection({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const members = useQuery({ queryKey: ["members", orgId], queryFn: () => access.members(orgId) });
  const keys = useQuery({ queryKey: ["api-keys", orgId], queryFn: () => access.keys(orgId) });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["members", orgId] });
    void qc.invalidateQueries({ queryKey: ["api-keys", orgId] });
  };
  const [draft, setDraft] = useState({ email: "", name: "", role: "developer" as Role });
  const add = useMutation({
    mutationFn: () => access.addMember(orgId, draft),
    onSuccess: () => {
      setDraft({ email: "", name: "", role: "developer" });
      refresh();
    },
  });
  const update = useMutation({
    mutationFn: ({ m, role, status }: { m: Member; role: Role; status: Member["status"] }) =>
      access.updateMember(orgId, m.id, { role, status }),
    onSuccess: refresh,
  });
  const [keyFor, setKeyFor] = useState<{ member: Member; name: string; role: Role } | null>(null);
  const createKey = useMutation({
    mutationFn: (k: { member: Member; name: string; role: Role }) =>
      access.createKey(orgId, {
        name: k.name,
        member_id: k.member.id,
        role: k.role,
        expires_in_days: 90,
      }),
    onSuccess: () => {
      setKeyFor(null);
      refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => access.revokeKey(orgId, id),
    onSuccess: refresh,
  });
  const error = add.error ?? update.error ?? createKey.error ?? revoke.error ?? members.error;

  return (
    <Section title="Team & API keys">
      <div className="grid gap-4 rounded-lg border border-line bg-ink-900 p-5">
        {members.data?.length === 0 && (
          <p className="text-base text-fg-muted">
            No members yet. Without members and keys this development API treats every caller as
            owner.
          </p>
        )}
        <ul className="divide-y divide-line">
          {members.data?.map((m) => (
            <li key={m.id} className="grid gap-2 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-base">
                  {m.name} <span className="text-fg-subtle">{m.email}</span>{" "}
                  {m.status === "removed" && <Badge tone="idle">removed</Badge>}
                </span>
                <span className="flex items-center gap-2">
                  <RoleSelect
                    label={`Role of ${m.email}`}
                    value={m.role}
                    onChange={(role) => update.mutate({ m, role, status: m.status })}
                  />
                  {m.status === "active" ? (
                    <>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setKeyFor({ member: m, name: "", role: m.role })}
                      >
                        New key
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => update.mutate({ m, role: m.role, status: "removed" })}
                      >
                        Remove
                      </Button>
                    </>
                  ) : (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => update.mutate({ m, role: m.role, status: "active" })}
                    >
                      Restore
                    </Button>
                  )}
                </span>
              </div>
              {keys.data
                ?.filter((k) => k.member_id === m.id)
                .map((k) => (
                  <div
                    key={k.id}
                    className="flex flex-wrap items-center gap-2 pl-4 text-sm text-fg-muted"
                  >
                    <span className="font-mono">{k.prefix}…</span>
                    <span>{k.name}</span>
                    <Badge tone={k.revoked_at ? "idle" : "info"}>
                      {k.revoked_at ? "revoked" : k.role}
                    </Badge>
                    <span className="text-fg-subtle">
                      used {k.last_used_at ? <RelativeTime iso={k.last_used_at} /> : "never"}
                      {k.expires_at && (
                        <>
                          {" "}
                          · expires <RelativeTime iso={k.expires_at} />
                        </>
                      )}
                    </span>
                    {!k.revoked_at && (
                      <Button size="sm" variant="ghost" onClick={() => revoke.mutate(k.id)}>
                        Revoke
                      </Button>
                    )}
                  </div>
                ))}
              {keyFor?.member.id === m.id && (
                <form
                  className="flex flex-wrap items-end gap-2 pl-4"
                  onSubmit={(e) => {
                    e.preventDefault();
                    createKey.mutate(keyFor);
                  }}
                >
                  <TextField
                    label="Key name"
                    value={keyFor.name}
                    onChange={(e) => setKeyFor({ ...keyFor, name: e.target.value })}
                    required
                  />
                  <RoleSelect
                    label="Key role"
                    value={keyFor.role}
                    onChange={(role) => setKeyFor({ ...keyFor, role })}
                  />
                  <Button type="submit" loading={createKey.isPending}>
                    Create key
                  </Button>
                  <Button variant="ghost" onClick={() => setKeyFor(null)}>
                    Cancel
                  </Button>
                </form>
              )}
            </li>
          ))}
        </ul>
        {createKey.data && (
          <div className="grid gap-2 rounded-md border border-warn/40 p-3 text-sm">
            <p>Copy the key for “{createKey.data.name}” now. It is not shown again.</p>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate font-mono">{createKey.data.token}</code>
              <Button
                size="sm"
                onClick={() =>
                  void navigator.clipboard
                    .writeText(createKey.data.token)
                    .then(() => toast.success("Key copied"))
                }
              >
                Copy
              </Button>
            </div>
          </div>
        )}
        <form
          className="grid gap-3 sm:grid-cols-[1fr_1fr_auto_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate();
          }}
        >
          <TextField
            label="Email"
            type="email"
            value={draft.email}
            onChange={(e) => setDraft({ ...draft, email: e.target.value })}
            required
          />
          <TextField
            label="Name"
            value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            required
          />
          <RoleSelect
            label="Role"
            value={draft.role}
            onChange={(role) => setDraft({ ...draft, role })}
          />
          <Button type="submit" loading={add.isPending}>
            Add member
          </Button>
        </form>
        <p className="text-xs text-fg-subtle">
          Roles: viewer reads · operator runs, cancels and decides approvals · developer edits and
          deploys outside production · admin manages people, keys, credentials, variables and
          production · owner everything. A key never exceeds its member’s role.
        </p>
        {error && <ErrorNotice error={error} />}
      </div>
    </Section>
  );
}
