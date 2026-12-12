import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { OrbitMark } from "../components/OrbitMark";
import { Button } from "../components/ui/Button";
import { errorMessage } from "../components/ui/ErrorNotice";
import { TextField } from "../components/ui/Field";
import { api, ApiError } from "../lib/api";
import { slugify } from "../lib/format";
import { setActiveOrganization } from "../lib/organization";

export function Onboarding() {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const effectiveSlug = slugTouched ? slug : slugify(name);

  const create = useMutation({
    mutationFn: () => api.createOrganization(name.trim(), effectiveSlug),
    onSuccess: (org) => setActiveOrganization(org.id),
  });

  const slugError =
    create.error instanceof ApiError && create.error.code === "organization_slug_taken"
      ? "This slug is already taken. Choose another."
      : null;

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <div className="grid min-h-dvh place-items-center px-6">
      <div className="w-full max-w-sm">
        <OrbitMark className="size-9" />
        <h1 className="mt-6 text-[22px] font-semibold tracking-tight">Create your organization</h1>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-muted">
          Workflows, credentials and executions belong to an organization and stay isolated from
          every other one.
        </p>
        <form onSubmit={submit} className="mt-8 flex flex-col gap-5">
          <TextField
            label="Organization name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
            required
            autoFocus
          />
          <TextField
            label="Slug"
            hint="Lowercase letters, numbers and hyphens."
            value={effectiveSlug}
            onChange={(e) => {
              setSlugTouched(true);
              setSlug(e.target.value);
            }}
            pattern="[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?"
            error={slugError}
            required
          />
          {create.isError && !slugError && (
            <p role="alert" className="text-[13px] text-danger">
              {errorMessage(create.error)}
            </p>
          )}
          <Button variant="primary" type="submit" disabled={create.isPending}>
            {create.isPending ? "Creating…" : "Create organization"}
          </Button>
        </form>
      </div>
    </div>
  );
}
