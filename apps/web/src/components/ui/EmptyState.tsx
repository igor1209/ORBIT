import type { LucideIcon } from "lucide-react";

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon?: LucideIcon;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-lg border border-dashed border-line-strong px-6 py-14 text-center">
      {Icon && <Icon aria-hidden className="mb-3 size-5 text-fg-subtle" strokeWidth={1.75} />}
      <p className="text-md font-medium">{title}</p>
      <p className="mt-1 max-w-sm text-base text-fg-muted">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
