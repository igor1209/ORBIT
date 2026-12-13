import { useInfiniteQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import { Button } from "../../components/ui/Button";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorNotice } from "../../components/ui/ErrorNotice";
import { PageHeader } from "../../components/ui/PageHeader";
import { RelativeTime } from "../../components/ui/RelativeTime";
import { SkeletonRows } from "../../components/ui/Skeleton";
import { access, type AuditEvent } from "../../lib/api";
import { useRequiredOrganization } from "../../lib/organization";
import { useTitle } from "../../lib/useTitle";

export function AuditPage() {
  useTitle("Audit log");
  const orgId = useRequiredOrganization();
  const pages = useInfiniteQuery({
    queryKey: ["audit", orgId],
    queryFn: ({ pageParam }) => access.audit(orgId, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => (last.length === 50 ? last.at(-1)?.created_at : undefined),
  });
  const rows = pages.data?.pages.flat() ?? [];
  return (
    <>
      <PageHeader
        title="Audit log"
        description="Every change through the API: who, what, which resource, when. Append-only. Needs the admin role."
      />
      {pages.isPending ? (
        <SkeletonRows count={5} />
      ) : pages.isError ? (
        <ErrorNotice error={pages.error} />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={ScrollText}
          title="Nothing recorded yet"
          description="Changes appear here as they happen."
        />
      ) : (
        <>
          <DataTable<AuditEvent>
            caption="Audit events"
            rows={rows}
            rowKey={(e) => e.id}
            columns={[
              { key: "when", header: "When", cell: (e) => <RelativeTime iso={e.created_at} /> },
              { key: "actor", header: "Actor", cell: (e) => e.actor },
              { key: "action", header: "Action", className: "font-mono", cell: (e) => e.action },
              {
                key: "resource",
                header: "Resource",
                cell: (e) => (
                  <span className="text-fg-muted">
                    {e.resource_type}{" "}
                    <span className="font-mono text-xs">{e.resource_id?.slice(-12)}</span>
                  </span>
                ),
              },
              {
                key: "data",
                header: "Details",
                className: "max-w-80 truncate font-mono text-xs text-fg-subtle",
                cell: (e) => JSON.stringify(e.data),
              },
            ]}
          />
          {pages.hasNextPage && (
            <div className="mt-4">
              <Button loading={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
                Load older
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
