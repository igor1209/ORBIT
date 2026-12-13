import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { Button } from "../../components/ui/Button";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { Section } from "../../components/ui/Section";
import { billing } from "../../lib/api";

export function TemplateGallery({ orgId }: { orgId: string }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const templates = useQuery({ queryKey: ["templates"], queryFn: billing.templates });
  const use = useMutation({
    mutationFn: (id: string) => billing.useTemplate(orgId, id),
    onSuccess: (wf) => {
      void qc.invalidateQueries({ queryKey: ["workflows", orgId] });
      void navigate(`/workflows/${wf.id}/edit`);
    },
  });
  if (!templates.data?.length) return null;
  return (
    <Section title="Start from a template" className="mt-10">
      {use.isError && (
        <div className="mb-4">
          <ErrorNotice error={use.error} />
        </div>
      )}
      <ul className="grid gap-3 sm:grid-cols-2">
        {templates.data.map((t) => (
          <li key={t.id} className="flex flex-col rounded-lg border border-line bg-ink-900 p-5">
            <p className="text-xs text-fg-subtle">{t.category}</p>
            <p className="mt-1 font-medium">{t.name}</p>
            <p className="mt-2 flex-1 text-sm text-fg-muted">{t.description}</p>
            {t.requirements.length > 0 && (
              <ul className="mt-3 list-disc pl-4 text-xs text-fg-subtle">
                {t.requirements.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            )}
            <div className="mt-4">
              <Button size="sm" onClick={() => use.mutate(t.id)} disabled={use.isPending}>
                Use template
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}
