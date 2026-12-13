import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/Dialog";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { KeyValue } from "../components/ui/KeyValue";
import { PageHeader } from "../components/ui/PageHeader";
import { RelativeTime } from "../components/ui/RelativeTime";
import { Section } from "../components/ui/Section";
import { Skeleton } from "../components/ui/Skeleton";
import { api } from "../lib/api";
import { BrowserKeySection } from "../features/access/BrowserKeySection";
import { TeamSection } from "../features/access/TeamSection";
import { UsageSection } from "../features/billing/UsageSection";
import { VariablesSection } from "../features/access/VariablesSection";
import { CredentialsSection } from "../features/ai/CredentialsSection";
import { forgetOrganization, useRequiredOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function OrganizationSettings() {
  useTitle("Organization");
  const orgId = useRequiredOrganization();
  const org = useQuery({
    queryKey: ["organization", orgId],
    queryFn: () => api.getOrganization(orgId),
  });
  const [confirm, setConfirm] = useState(false);

  return (
    <>
      <PageHeader title="Organization" description="Identity of the active organization." />
      <div className="grid max-w-2xl gap-10">
        <Section title="Details">
          <div className="rounded-lg border border-line bg-ink-900 p-5">
            {org.isPending ? (
              <Skeleton className="h-20" />
            ) : org.isError ? (
              <ErrorNotice error={org.error} onRetry={() => void org.refetch()} />
            ) : (
              <KeyValue
                items={[
                  { label: "Name", value: org.data.name },
                  { label: "Slug", value: org.data.slug, mono: true },
                  { label: "Plan", value: org.data.plan },
                  { label: "ID", value: org.data.id, mono: true, copy: org.data.id },
                  { label: "Created", value: <RelativeTime iso={org.data.created_at} /> },
                ]}
              />
            )}
          </div>
        </Section>
        <UsageSection orgId={orgId} />
        <TeamSection orgId={orgId} />
        <VariablesSection orgId={orgId} />
        <CredentialsSection orgId={orgId} />
        <BrowserKeySection />
        <Section title="This browser">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-line bg-ink-900 p-5">
            <p className="max-w-md text-base text-fg-muted">
              Until sign-in exists, this browser remembers which organizations you opened. Removing
              it here does not delete the organization or its data; keep its ID to reopen it.
            </p>
            <Button variant="danger" onClick={() => setConfirm(true)}>
              Remove from this browser
            </Button>
          </div>
        </Section>
      </div>
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        onConfirm={() => forgetOrganization(orgId)}
        destructive
        title="Remove this organization from the browser?"
        description={`Copy its ID first if you want to reopen it later: ${orgId}`}
        confirmLabel="Remove from browser"
      />
    </>
  );
}
