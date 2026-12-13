import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { OrbitWordmark } from "../components/OrbitMark";
import { Button } from "../components/ui/Button";
import { errorMessage } from "../components/ui/ErrorNotice";
import { TextField } from "../components/ui/Field";
import { api, ApiError, browserKey } from "../lib/api";
import { slugify } from "../lib/format";
import { setActiveOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function Onboarding() {
  useTitle("Get started");
  const qc = useQueryClient();
  const key = browserKey.get();
  const orgs = useQuery({
    queryKey: ["organizations"],
    queryFn: api.listOrganizations,
    retry: false,
  });
  const known = orgs.data ?? [];
  const needsKey = orgs.error instanceof ApiError && orgs.error.status === 401;
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const effectiveSlug = slugTouched ? slug : slugify(name);

  const create = useMutation({
    mutationFn: () => api.createOrganization(name.trim(), effectiveSlug),
    onSuccess: (org) => {
      void qc.invalidateQueries({ queryKey: ["organizations"] });
      setActiveOrganization(org.id);
    },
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
        {needsKey ? (
          <SignIn />
        ) : orgs.isError ? (
          <p role="alert" className="mt-6 text-base text-danger">
            {errorMessage(orgs.error)}
          </p>
        ) : null}
        {known.length > 0 && (
          <section aria-labelledby="known" className="mt-6">
            <h1 id="known" className="text-xl font-semibold tracking-tight">
              Choose an organization
            </h1>
            <ul className="mt-4 divide-y divide-line overflow-hidden rounded-lg border border-line">
              {known.map((o) => (
                <li key={o.id}>
                  <button
                    onClick={() => setActiveOrganization(o.id)}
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

        {orgs.isSuccess && !key && (
          <>
            <h2
              className={
                known.length
                  ? "mt-10 text-md font-medium"
                  : "mt-6 text-xl font-semibold tracking-tight"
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
          </>
        )}
        {orgs.isSuccess && (key ? <SignedIn token={key} /> : <SignInLater />)}
      </div>
    </div>
  );
}

/** Check the key against the API before keeping it; one organization opens straight away. */
function SignIn({ inline = false }: { inline?: boolean }) {
  const qc = useQueryClient();
  const [token, setToken] = useState("");
  const signIn = useMutation({
    mutationFn: async () => {
      browserKey.set(token.trim());
      try {
        return await api.listOrganizations();
      } catch (e) {
        browserKey.set(null);
        throw e;
      }
    },
    onSuccess: (list) => {
      qc.setQueryData(["organizations"], list);
      const [first, ...rest] = list;
      if (first && rest.length === 0) setActiveOrganization(first.id);
    },
  });
  return (
    <section aria-labelledby={inline ? undefined : "sign-in"} className={inline ? "" : "mt-6"}>
      {!inline && (
        <h1 id="sign-in" className="text-xl font-semibold tracking-tight">
          Sign in
        </h1>
      )}
      <p className="mt-1.5 text-base text-fg-muted">
        Paste an API key. An owner creates the first one on the server with{" "}
        <span className="font-mono text-sm">python -m orbit.access.bootstrap</span>; admins create
        more in Organization settings.
      </p>
      <form
        className="mt-6 flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault();
          signIn.mutate();
        }}
      >
        <TextField
          label="API key"
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder="orbit_…"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          error={signIn.isError ? errorMessage(signIn.error) : null}
          required
          autoFocus={!inline}
        />
        <Button variant="primary" type="submit" loading={signIn.isPending}>
          Sign in
        </Button>
      </form>
    </section>
  );
}

function SignedIn({ token }: { token: string }) {
  const qc = useQueryClient();
  return (
    <p className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-4 text-base text-fg-muted">
      <span>
        Signed in with <span className="font-mono">{token.slice(0, 12)}…</span>
      </span>
      <Button
        variant="ghost"
        onClick={() => {
          browserKey.set(null);
          void qc.resetQueries();
        }}
      >
        Sign out
      </Button>
    </p>
  );
}

function SignInLater() {
  return (
    <details className="mt-8 border-t border-line pt-4">
      <summary className="cursor-pointer text-base text-fg-muted hover:text-fg">
        Sign in with an API key
      </summary>
      <SignIn inline />
    </details>
  );
}
