import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextArea } from "../../components/ui/Field";
import { Section } from "../../components/ui/Section";
import { Tabs } from "../../components/ui/Tabs";
import { toast } from "../../components/ui/Toast";
import { access, type VariableScopes } from "../../lib/api";

type Scope = keyof VariableScopes;

/** Non-secret values runs read as `vars.*`. A run in an environment sees global + that one. */
export function VariablesSection({ orgId }: { orgId: string }) {
  const [scope, setScope] = useState<Scope>("global");
  const vars = useQuery({ queryKey: ["variables", orgId], queryFn: () => access.variables(orgId) });
  return (
    <Section title="Environment variables">
      <div className="grid gap-3 rounded-lg border border-line bg-ink-900 p-5">
        <Tabs
          label="Variable scope"
          value={scope}
          onChange={setScope}
          items={(["global", "development", "staging", "production"] as const).map((s) => ({
            value: s,
            label: s,
          }))}
        />
        {vars.isError && <ErrorNotice error={vars.error} />}
        {vars.data && <Editor key={scope} orgId={orgId} scope={scope} initial={vars.data[scope]} />}
        <p className="text-xs text-fg-subtle">
          Copied into each run and visible in its history: put API keys in Credentials, never here.
        </p>
      </div>
    </Section>
  );
}

function Editor({
  orgId,
  scope,
  initial,
}: {
  orgId: string;
  scope: Scope;
  initial: Record<string, unknown>;
}) {
  const qc = useQueryClient();
  const [text, setText] = useState(JSON.stringify(initial, null, 2));
  const [parseError, setParseError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (values: Record<string, unknown>) => access.putVariables(orgId, scope, values),
    onSuccess: () => {
      toast.success(`${scope} variables saved`);
      void qc.invalidateQueries({ queryKey: ["variables", orgId] });
    },
  });
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        try {
          const value: unknown = JSON.parse(text);
          if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error();
          setParseError(null);
          save.mutate(value as Record<string, unknown>);
        } catch {
          setParseError('Enter a JSON object, for example {"api_url": "https://…"}');
        }
      }}
    >
      <TextArea
        label={`${scope} (JSON object)`}
        rows={6}
        className="font-mono"
        value={text}
        error={parseError ?? undefined}
        onChange={(e) => setText(e.target.value)}
      />
      <div>
        <Button type="submit" loading={save.isPending}>
          Save {scope}
        </Button>
      </div>
      {save.isError && <ErrorNotice error={save.error} />}
    </form>
  );
}
