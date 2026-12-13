import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { browserKey } from "../lib/api";
import { Onboarding } from "./Onboarding";

const ORG = { id: "o1", name: "Grupo França", slug: "grupo-franca", plan: "free", created_at: "" };
const unauthenticated = {
  error: { code: "unauthenticated", message: "Invalid, expired or revoked API key", details: null },
};

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

/** Answers 401 without a valid key, else the key's organization. */
function stubApi(validKey: string) {
  const fetch = vi.fn(async (_: string, init?: RequestInit) => {
    const auth = new Headers(init?.headers).get("Authorization");
    return auth === `Bearer ${validKey}`
      ? new Response(JSON.stringify([ORG]), { status: 200 })
      : new Response(JSON.stringify(unauthenticated), { status: 401 });
  });
  vi.stubGlobal("fetch", fetch);
}

function renderOnboarding() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <Onboarding />
    </QueryClientProvider>,
  );
}

async function signIn(token: string) {
  fireEvent.change(await screen.findByLabelText("API key"), { target: { value: token } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("Onboarding sign-in", () => {
  it("opens the key's only organization without asking for its ID", async () => {
    stubApi("orbit_good");
    renderOnboarding();
    await signIn("orbit_good");
    await waitFor(() => expect(localStorage.getItem("orbit.organizationId")).toBe("o1"));
    expect(browserKey.get()).toBe("orbit_good");
  });

  it("keeps a rejected key out of the browser", async () => {
    stubApi("orbit_good");
    renderOnboarding();
    await signIn("orbit_bad");
    expect(await screen.findByText("Invalid, expired or revoked API key")).toBeTruthy();
    expect(browserKey.get()).toBeNull();
    expect(localStorage.getItem("orbit.organizationId")).toBeNull();
  });
});
