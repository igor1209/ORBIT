export function OrbitMark({ className = "size-6" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <ellipse
        cx="16"
        cy="16"
        rx="11"
        ry="6.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        transform="rotate(-28 16 16)"
      />
      <circle cx="16" cy="16" r="3.2" fill="currentColor" />
      <circle cx="25" cy="10.6" r="2.4" className="fill-flare" />
    </svg>
  );
}
