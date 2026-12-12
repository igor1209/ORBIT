import { ChevronRight } from "lucide-react";
import { Link } from "react-router";

export type Crumb = { label: string; to: string };

export function PageHeader({
  title,
  description,
  breadcrumbs,
  meta,
  actions,
}: {
  title: React.ReactNode;
  description?: string;
  breadcrumbs?: Crumb[];
  meta?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="mb-8">
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="mb-2">
          <ol className="flex items-center gap-1 text-sm text-fg-muted">
            {breadcrumbs.map((c) => (
              <li key={c.to} className="flex items-center gap-1">
                <Link to={c.to} className="hover:text-fg">
                  {c.label}
                </Link>
                <ChevronRight aria-hidden className="size-3 text-fg-subtle" />
              </li>
            ))}
          </ol>
        </nav>
      )}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            {meta}
          </div>
          {description && <p className="mt-1 text-base text-fg-muted">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}
