import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Button } from "../../components/ui/Button";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { TextArea, TextField } from "../../components/ui/Field";
import { JsonView } from "../../components/ui/JsonView";
import { PageHeader } from "../../components/ui/PageHeader";
import { Section } from "../../components/ui/Section";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { toast } from "../../components/ui/Toast";
import { ai, type Agent, type AgentInput } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";

const DEFAULTS: AgentInput = {
  description: "",
  instructions: "",
  provider: "anthropic",
  model: "claude-opus-5-5",
  credential_id: null,
  tools: [],
  delegates: [],
  max_iterations: 6,
  max_tool_calls: 10,
  max_output_tokens: 4000,
  status: "active",
};

const SELECT =
  "h-9 w-full rounded-md border border-line bg-ink-950 px-2.5 text-base outline-none focus-visible:border-accent";

export function AgentEditor() {
  const { agentId } = useParams();
  const orgId = useRequiredOrganization();
  const agent = useQuery({
    queryKey: ["agent", orgId, agentId],
    queryFn: () => ai.agent(orgId, agentId ?? ""),
    enabled: Boolean(agentId),
  });
  useTitle(agent.data?.name ?? "New agent");
  if (agentId && agent.isPending) return <SkeletonRows count={6} />;
  if (agentId && agent.isError) return <ErrorNotice error={agent.error} />;
  return <Form key={agent.data?.updated_at ?? "new"} orgId={orgId} agent={agent.data} />;
}

function Form({ orgId, agent }: { orgId: string; agent?: Agent }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState(agent?.name ?? "");
  const [form, setForm] = useState<AgentInput>(() =>
    agent
      ? (Object.fromEntries(
          Object.keys(DEFAULTS).map((k) => [k, agent[k as keyof AgentInput]]),
        ) as AgentInput)
      : DEFAULTS,
  );
  const set = <K extends keyof AgentInput>(key: K, value: AgentInput[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const toggle = (key: "tools" | "delegates", value: string) =>
    set(
      key,
      form[key].includes(value) ? form[key].filter((v) => v !== value) : [...form[key], value],
    );

  const models = useQuery({ queryKey: ["ai-models"], queryFn: ai.models });
  const tools = useQuery({ queryKey: ["ai-tools"], queryFn: ai.tools });
  const creds = useQuery({
    queryKey: ["credentials", orgId],
    queryFn: () => ai.credentials(orgId),
  });
  const others = useQuery({ queryKey: ["agents", orgId], queryFn: () => ai.agents(orgId) });

  const save = useMutation({
    mutationFn: () =>
      agent ? ai.updateAgent(orgId, agent.id, form) : ai.createAgent(orgId, { ...form, name }),
    onSuccess: (saved) => {
      void qc.invalidateQueries({ queryKey: ["agents", orgId] });
      qc.setQueryData(["agent", orgId, saved.id], saved);
      toast.success(agent ? "Agent saved" : "Agent created");
      if (!agent) void navigate(`/ai/agents/${saved.id}`, { replace: true });
    },
  });

  return (
    <>
      <PageHeader
        title={agent ? agent.name : "New agent"}
        breadcrumbs={[{ label: "Agents", to: "/ai/agents" }]}
        description={agent?.problems.join(" · ") || undefined}
        actions={
          <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>
            {agent ? "Save agent" : "Create agent"}
          </Button>
        }
      />
      {save.isError && (
        <div className="mb-6">
          <ErrorNotice error={save.error} />
        </div>
      )}
      <div className="grid gap-10 lg:grid-cols-[1fr_20rem]">
        <div className="grid content-start gap-6">
          {!agent && (
            <TextField
              label="Name"
              hint="Letters, numbers, - and _. Workflows refer to the agent by this name."
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          )}
          <TextField
            label="Description"
            value={form.description}
            onChange={(e) => set("description", e.target.value)}
          />
          <TextArea
            label="Instructions"
            hint="What the agent is for, how to work, and what a finished answer looks like."
            rows={10}
            value={form.instructions}
            onChange={(e) => set("instructions", e.target.value)}
          />
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-[12px] font-medium text-fg-muted">Authorized tools</legend>
            {tools.data?.map((t) => (
              <label key={t.name} className="flex items-start gap-2 text-base">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={form.tools.includes(t.name)}
                  onChange={() => toggle("tools", t.name)}
                />
                <span>
                  <span className="font-mono">{t.name}</span>
                  <span className="block text-sm text-fg-muted">{t.description}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-[12px] font-medium text-fg-muted">May delegate to</legend>
            {others.data?.filter((a) => a.name !== (agent?.name ?? name)).length ? (
              others.data
                .filter((a) => a.name !== (agent?.name ?? name))
                .map((a) => (
                  <label key={a.id} className="flex items-center gap-2 text-base">
                    <input
                      type="checkbox"
                      checked={form.delegates.includes(a.name)}
                      onChange={() => toggle("delegates", a.name)}
                    />
                    <span className="font-mono">{a.name}</span>
                  </label>
                ))
            ) : (
              <p className="text-sm text-fg-muted">No other agents in this organization.</p>
            )}
          </fieldset>
        </div>

        <div className="grid content-start gap-6">
          <label className="grid gap-1.5 text-[12px] font-medium text-fg-muted">
            Model
            <select
              className={SELECT}
              value={form.model}
              onChange={(e) => set("model", e.target.value)}
            >
              {models.data?.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
          <label className="grid gap-1.5 text-[12px] font-medium text-fg-muted">
            Credential
            <select
              className={SELECT}
              value={form.credential_id ?? ""}
              onChange={(e) => set("credential_id", e.target.value || null)}
            >
              <option value="">None</option>
              {creds.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <span className="font-normal text-fg-subtle">
              Keys live in{" "}
              <Link className="underline" to="/settings/organization">
                Organization
              </Link>
              .
            </span>
          </label>
          {(
            [
              ["max_iterations", "Max iterations", 1, 20],
              ["max_tool_calls", "Max tool calls", 0, 50],
              ["max_output_tokens", "Max output tokens per call", 256, 16000],
            ] as const
          ).map(([key, label, min, max]) => (
            <TextField
              key={key}
              label={label}
              type="number"
              min={min}
              max={max}
              value={form[key]}
              onChange={(e) => set(key, Number(e.target.value))}
            />
          ))}
          <label className="flex items-center gap-2 text-base">
            <input
              type="checkbox"
              checked={form.status === "paused"}
              onChange={(e) => set("status", e.target.checked ? "paused" : "active")}
            />
            Paused (workflow runs using it fail)
          </label>
        </div>
      </div>
      {agent && <Playground orgId={orgId} agent={agent} />}
    </>
  );
}

function Playground({ orgId, agent }: { orgId: string; agent: Agent }) {
  const [task, setTask] = useState("");
  const test = useMutation({ mutationFn: () => ai.testAgent(orgId, agent.id, task) });
  return (
    <Section title="Playground" className="mt-10">
      <div className="grid gap-3 rounded-lg border border-dashed border-line-strong p-5">
        <p className="text-sm text-fg-muted">
          Test run outside any workflow. It calls the real model and the agent&apos;s tools, and
          counts toward usage. Uses the saved configuration.
        </p>
        <TextArea label="Task" rows={3} value={task} onChange={(e) => setTask(e.target.value)} />
        <div>
          <Button loading={test.isPending} disabled={!task.trim()} onClick={() => test.mutate()}>
            Run test
          </Button>
        </div>
        {test.isError && <ErrorNotice error={test.error} />}
        {test.data && (
          <>
            <p className="whitespace-pre-wrap text-base">{test.data.answer}</p>
            <JsonView label="Trace" value={test.data.trace} />
          </>
        )}
      </div>
    </Section>
  );
}
