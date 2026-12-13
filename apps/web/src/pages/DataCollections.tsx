import { useQuery } from "@tanstack/react-query";
import { Database } from "lucide-react";
import { useState } from "react";
import { DataTable } from "../components/ui/DataTable";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { JsonView } from "../components/ui/JsonView";
import { PageHeader } from "../components/ui/PageHeader";
import { RelativeTime } from "../components/ui/RelativeTime";
import { Section } from "../components/ui/Section";
import { SkeletonRows } from "../components/ui/Skeleton";
import { data, type Collection, type DataRecord } from "../lib/api";
import { useRequiredOrganization } from "../lib/organization";
import { useTitle } from "../lib/useTitle";

export function DataCollections() {
  useTitle("Data");
  const orgId = useRequiredOrganization();
  const [open, setOpen] = useState<string | null>(null);
  const collections = useQuery({
    queryKey: ["collections", orgId],
    queryFn: () => data.collections(orgId),
  });

  return (
    <>
      <PageHeader
        title="Data"
        description="Records your workflows saved with the Data Store node."
      />
      {collections.isPending ? (
        <SkeletonRows count={3} />
      ) : collections.isError ? (
        <ErrorNotice error={collections.error} />
      ) : collections.data.length === 0 ? (
        <EmptyState
          icon={Database}
          title="No records yet"
          description="Add a Data Store node to a workflow and run it. Saved records appear here."
        />
      ) : (
        <div className="grid gap-10">
          <DataTable<Collection>
            caption="Collections"
            rows={collections.data}
            rowKey={(c) => c.name}
            columns={[
              {
                key: "name",
                header: "Collection",
                cell: (c) => (
                  <button
                    className="font-mono text-left hover:underline"
                    aria-expanded={open === c.name}
                    onClick={() => setOpen(open === c.name ? null : c.name)}
                  >
                    {c.name}
                  </button>
                ),
              },
              { key: "records", header: "Records", align: "right", cell: (c) => c.records },
              {
                key: "updated",
                header: "Last write",
                align: "right",
                cell: (c) => <RelativeTime iso={c.updated_at} />,
              },
            ]}
          />
          {open && <Records orgId={orgId} collection={open} />}
        </div>
      )}
    </>
  );
}

function Records({ orgId, collection }: { orgId: string; collection: string }) {
  const records = useQuery({
    queryKey: ["records", orgId, collection],
    queryFn: () => data.records(orgId, collection),
  });
  return (
    <Section title={`${collection} · latest 50`}>
      {records.isPending ? (
        <SkeletonRows count={3} />
      ) : records.isError ? (
        <ErrorNotice error={records.error} />
      ) : (
        <DataTable<DataRecord>
          caption={`Records in ${collection}`}
          rows={records.data}
          rowKey={(r) => r.key}
          columns={[
            { key: "key", header: "Key", className: "font-mono", cell: (r) => r.key },
            {
              key: "data",
              header: "Data",
              cell: (r) => <JsonView label={`Record ${r.key}`} value={r.data} />,
            },
            {
              key: "updated",
              header: "Updated",
              align: "right",
              cell: (r) => <RelativeTime iso={r.updated_at} />,
            },
          ]}
        />
      )}
    </Section>
  );
}
