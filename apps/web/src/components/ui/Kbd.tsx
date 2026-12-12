export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-sm border border-line-strong bg-ink-900 px-1 font-mono text-xs text-fg-muted">
      {children}
    </kbd>
  );
}
