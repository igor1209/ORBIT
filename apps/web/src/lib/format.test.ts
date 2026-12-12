import { describe, expect, it } from "vitest";
import { relativeTime, slugify } from "./format";

describe("slugify", () => {
  it("produces slugs the API accepts", () => {
    expect(slugify("  Ação & Operações Ltda. ")).toBe("acao-operacoes-ltda");
    expect(slugify("---")).toBe("");
    expect(slugify("a".repeat(70) + " b")).toHaveLength(63);
  });
});

describe("relativeTime", () => {
  it("formats past instants", () => {
    const now = Date.parse("2026-01-01T12:00:00Z");
    expect(relativeTime("2026-01-01T11:59:30Z", now)).toBe("just now");
    expect(relativeTime("2026-01-01T10:00:00Z", now)).toBe("2 hours ago");
  });
});
