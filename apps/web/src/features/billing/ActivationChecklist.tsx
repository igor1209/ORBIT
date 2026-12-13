import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { Link } from "react-router";
import { Section } from "../../components/ui/Section";
import { billing } from "../../lib/api";

// Each step is read from real rows (GET /usage → activation); nothing is ticked by hand.
const STEPS: { key: string; label: string; to: string }[] = [
  {
    key: "created_workflow",
    label: "Create a workflow, or start from a template",
    to: "/workflows",
  },
  { key: "published_workflow", label: "Publish a version", to: "/workflows" },
  { key: "completed_run", label: "Complete a run", to: "/executions" },
  { key: "invited_member", label: "Add a teammate", to: "/settings/organization" },
  { key: "created_agent", label: "Create an AI agent (optional)", to: "/ai/agents" },
  { key: "deployed_to_production", label: "Deploy to production", to: "/workflows" },
];

export function ActivationChecklist({ orgId }: { orgId: string }) {
  const usage = useQuery({ queryKey: ["usage", orgId], queryFn: () => billing.usage(orgId) });
  const done = usage.data?.activation;
  if (!done || STEPS.every((s) => done[s.key])) return null;
  const count = STEPS.filter((s) => done[s.key]).length;
  return (
    <Section title={`Get started · ${count} of ${STEPS.length}`}>
      <ol className="divide-y divide-line overflow-hidden rounded-lg border border-line">
        {STEPS.map((s) => (
          <li key={s.key}>
            <Link
              to={s.to}
              className="flex items-center gap-3 bg-ink-900 px-5 py-3 outline-offset-[-2px] hover:bg-ink-850"
            >
              <span
                className={`grid size-5 place-items-center rounded-full border ${done[s.key] ? "border-ok bg-ok/15 text-ok" : "border-line"}`}
              >
                {done[s.key] && <Check aria-hidden className="size-3" />}
              </span>
              <span className={done[s.key] ? "text-fg-subtle line-through" : ""}>{s.label}</span>
              <span className="sr-only">{done[s.key] ? "(done)" : "(to do)"}</span>
            </Link>
          </li>
        ))}
      </ol>
    </Section>
  );
}
