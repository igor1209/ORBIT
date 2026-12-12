const TONES = {
  ok: "bg-ok",
  warn: "bg-warn",
  danger: "bg-danger",
  idle: "bg-fg-subtle",
} as const;

export type Tone = keyof typeof TONES;

export function StatusDot({ tone }: { tone: Tone }) {
  return (
    <span aria-hidden className={`inline-block size-1.5 shrink-0 rounded-full ${TONES[tone]}`} />
  );
}

export function Badge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <span className="inline-flex h-5 items-center gap-1.5 rounded-full border border-line px-2 text-[11px] font-medium text-fg-muted">
      <StatusDot tone={tone} />
      {children}
    </span>
  );
}
