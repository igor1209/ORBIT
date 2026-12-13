import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { Section } from "../../components/ui/Section";
import { browserKey } from "../../lib/api";

/** Act as a member in this browser, e.g. to check what a role can do. */
export function BrowserKeySection() {
  const qc = useQueryClient();
  const [active, setActive] = useState(browserKey.get());
  const [token, setToken] = useState("");
  const apply = (value: string | null) => {
    browserKey.set(value);
    setActive(value);
    setToken("");
    void qc.invalidateQueries();
  };
  return (
    <Section title="API key in this browser">
      <div className="grid gap-3 rounded-lg border border-line bg-ink-900 p-5 text-base">
        {active ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              Requests use key <span className="font-mono">{active.slice(0, 12)}…</span>
            </span>
            <Button variant="ghost" onClick={() => apply(null)}>
              Stop using key
            </Button>
          </div>
        ) : (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              apply(token.trim());
            }}
          >
            <div className="min-w-60 flex-1">
              <TextField
                label="API key"
                type="password"
                autoComplete="off"
                hint="Stored in this browser only. Required when the API runs with ORBIT_AUTH_REQUIRED."
                value={token}
                onChange={(e) => setToken(e.target.value)}
                required
              />
            </div>
            <Button type="submit">Use key</Button>
          </form>
        )}
      </div>
    </Section>
  );
}
