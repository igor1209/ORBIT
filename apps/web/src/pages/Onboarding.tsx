import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { OrbitWordmark } from "../components/OrbitMark";
import { Button } from "../components/ui/Button";
import { errorMessage } from "../components/ui/ErrorNotice";
import { TextField } from "../components/ui/Field";
import { api, ApiError } from "../lib/api";
import { slugify } from "../lib/format";
import { rememberOrganization, useKnownOrganizations } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function Onboarding() {
  useTitle("Get started");
  const known = useKnownOrganizations();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const effectiveSlug = slugTouched ? slug : slugify(name);

  const create = useMutation({
    mutationFn: () => api.createOrganization(name.trim(), effectiveSlug),
    onSuccess: rememberOrganization,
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
    <div className="grid min-h-dvh place-items-center px-6 py-12">
      <div className="w-full max-w-sm">
        <OrbitWordmark className="h-6 w-auto text-fg" />
        {known.length > 0 && (
          <section aria-labelledby="known" className="mt-6">
            <h1 id="known" className="text-xl font-semibold tracking-tight">
              Choose an organization
            </h1>
            <ul className="mt-4 divide-y divide-line overflow-hidden rounded-lg border border-line">
              {known.map((o) => (
                <li key={o.id}>
                  <button
                    onClick={() => rememberOrganization(o)}
                    className="flex w-full items-center gap-3 bg-ink-900 px-4 py-3 text-left outline-offset-[-2px] hover:bg-ink-850"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-base font-medium">{o.name}</span>
                      <span className="block truncate font-mono text-xs text-fg-subtle">
                        {o.slug}
                      </span>
                    </span>
                    <ArrowRight aria-hidden className="size-4 text-fg-subtle" />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <h2
          className={
            known.length ? "mt-10 text-md font-medium" : "mt-6 text-xl font-semibold tracking-tight"
          }
        >
          Create {known.length ? "another" : "your"} organization
        </h2>
        <p className="mt-1.5 text-base text-fg-muted">
          Workflows, credentials and executions belong to an organization and stay isolated from
          every other one.
        </p>
        <form onSubmit={submit} className="mt-6 flex flex-col gap-5">
          <TextField
            label="Organization name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
            required
            autoFocus={known.length === 0}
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
            <p role="alert" className="text-base text-danger">
              {errorMessage(create.error)}
            </p>
          )}
          <Button variant="primary" type="submit" loading={create.isPending}>
            Create organization
          </Button>
        </form>
        <OpenById />
      </div>
    </div>
  );
}

function OpenById() {
  const [id, setId] = useState("");
  const open = useMutation({
    mutationFn: () => api.getOrganization(id.trim()),
    onSuccess: rememberOrganization,
  });
  const invalid = id.trim() !== "" && !UUID.test(id.trim());
  return (
    <details className="mt-8 border-t border-line pt-4">
      <summary className="cursor-pointer text-base text-fg-muted hover:text-fg">
        Open an existing organization by ID
      </summary>
      <form
        className="mt-4 flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          open.mutate();
        }}
      >
        <TextField
          label="Organization ID"
          value={id}
          onChange={(e) => setId(e.target.value)}
          error={
            invalid
              ? "An organization ID is a UUID."
              : open.isError
                ? errorMessage(open.error)
                : null
          }
          spellCheck={false}
        />
        <Button type="submit" disabled={!id.trim() || invalid} loading={open.isPending}>
          Open organization
        </Button>
      </form>
    </details>
  );
}
