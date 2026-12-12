import { useId } from "react";

export function Section({
  title,
  actions,
  className = "",
  children,
}: {
  title: string;
  actions?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={className}>
      <div className="mb-3 flex items-center justify-between gap-4">
        <h2 id={id} className="text-md font-medium">
          {title}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}
