import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";

afterEach(() => vi.unstubAllGlobals());

function stubFetch(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  );
}

describe("api client", () => {
  it("maps ORBIT error envelopes to ApiError", async () => {
    stubFetch(409, { error: { code: "organization_slug_taken", message: "taken", details: null } });
    const err = await api.createOrganization("A", "a").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "organization_slug_taken" });
  });

  it("treats a degraded readiness (503) as a reading, not a failure", async () => {
    stubFetch(503, { status: "degraded", version: "0.1.0", components: {} });
    await expect(api.health()).resolves.toMatchObject({ status: "degraded" });
  });
});
