const TONES = {
  ok: "bg-ok",
  warn: "bg-warn",
  danger: "bg-danger",
  info: "bg-info",
  idle: "bg-fg-subtle",
} as const;

export type Tone = keyof typeof TONES;

export function StatusDot({ tone, pulse = false }: { tone: Tone; pulse?: boolean }) {
  return (
    <span
      aria-hidden
      className={`inline-block size-1.5 shrink-0 rounded-full ${TONES[tone]} ${pulse ? "animate-pulse" : ""}`}
    />
  );
}

export function Badge({
  tone,
  pulse,
  children,
}: {
  tone: Tone;
  pulse?: boolean;
  children: React.ReactNode;
}) {
  return (
    <span className="inline-flex h-5 shrink-0 items-center gap-1.5 rounded-full border border-line px-2 text-xs font-medium text-fg-muted">
      <StatusDot tone={tone} pulse={pulse} />
      {children}
    </span>
  );
}
