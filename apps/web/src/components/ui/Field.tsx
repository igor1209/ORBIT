import { useId, type InputHTMLAttributes, type TextareaHTMLAttributes } from "react";

const CONTROL =
  "w-full rounded-md border border-line bg-ink-900 px-3 text-[13px] text-fg placeholder:text-fg-subtle transition-colors duration-150 hover:border-line-strong focus:border-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-flare/70 aria-[invalid=true]:border-danger";

type Common = { label: string; hint?: string; error?: string | null };

function Wrapper({
  id,
  label,
  hint,
  error,
  children,
}: Common & { id: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[12px] font-medium text-fg-muted">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-msg`} className="text-[12px] text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-msg`} className="text-[12px] text-fg-subtle">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function TextField({
  label,
  hint,
  error,
  ...props
}: Common & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <Wrapper id={id} label={label} hint={hint} error={error}>
      <input
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? `${id}-msg` : undefined}
        className={`${CONTROL} h-9`}
        {...props}
      />
    </Wrapper>
  );
}

export function TextArea({
  label,
  hint,
  error,
  ...props
}: Common & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return (
    <Wrapper id={id} label={label} hint={hint} error={error}>
      <textarea
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? `${id}-msg` : undefined}
        className={`${CONTROL} py-2 font-mono text-[12px] leading-relaxed`}
        {...props}
      />
    </Wrapper>
  );
}
