import { Link } from "react-router";
import { JobList } from "../components/JobList";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { SourceCheckResult } from "../components/SourceCheckResult";
import { ActionError, Button, buttonClass } from "../components/ui";
import { useClusters, useTestSource } from "../hooks/useClusters";
import { useStartImport } from "../hooks/useData";
import { isActive, useJobs } from "../hooks/useJobs";
import type { Cluster } from "../types/api";
import { formatTime } from "../utils/format";
import { t } from "../i18n";

function schedule({ enabled, auto_import, import_interval_minutes: minutes }: Cluster): string {
  if (!enabled) return t("The cluster is disabled, so nothing is imported.");
  if (!auto_import) return t("Imported on request.");
  return t("Imported automatically every {minutes} minutes.", { minutes: String(minutes) });
}

function ClusterFolder({ cluster }: { cluster: Cluster }) {
  const check = useTestSource();
  const start = useStartImport();
  const { data: jobs } = useJobs();
  const running = jobs?.some(
    (job) => job.type === "import" && job.subject === cluster.cluster_id && isActive(job),
  );
  return (
    <li className="space-y-3 px-5 py-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-medium">{cluster.display_name}</p>
          <p className="text-sm break-all text-muted">{cluster.folder_path}</p>
          <p className="text-sm text-muted">
            {schedule(cluster)}{" "}
            {cluster.last_import_success_at
              ? t("Last success {last_import_success_at}.", {
                  last_import_success_at: formatTime(cluster.last_import_success_at),
                })
              : t("No successful import yet.")}
          </p>
        </div>
        <div className="flex gap-3">
          <Button
            disabled={check.isPending}
            onClick={() => {
              check.mutate(cluster.cluster_id);
            }}
          >
            {t("Check folder")}
          </Button>
          <Button
            variant="primary"
            disabled={!cluster.enabled || running || start.isPending}
            onClick={() => {
              start.mutate(cluster.cluster_id);
            }}
          >
            {running ? t("Importing") : t("Import now")}
          </Button>
        </div>
      </div>
      {check.data && <SourceCheckResult check={check.data} />}
      <ActionError error={check.error ?? start.error} />
    </li>
  );
}

function NoFolders() {
  return (
    <>
      <EmptyState title={t("No cluster reads from a folder")}>
        {t(
          "Add a cluster with a local or shared folder as its data source. Synthetic datasets are imported as part of their generation.",
        )}
      </EmptyState>
      <div className="px-5 pb-5 sm:pl-15">
        <Link to="/settings/clusters/_new" className={buttonClass()}>
          {t("Add a cluster")}
        </Link>
      </div>
    </>
  );
}

export function ImportDataPage() {
  const clusters = useClusters();
  return (
    <Page
      title={t("Import data")}
      description={t("Load collected metric files from a cluster's folder into the database.")}
    >
      <div className="space-y-6">
        <Panel title={t("Cluster folders")}>
          <QueryView query={clusters} label={t("Loading clusters")}>
            {({ items }) => {
              const own = items.filter((cluster) => cluster.source_type !== "synthetic");
              if (own.length === 0) return <NoFolders />;
              return (
                <ul className="divide-y divide-line">
                  {own.map((cluster) => (
                    <ClusterFolder key={cluster.id} cluster={cluster} />
                  ))}
                </ul>
              );
            }}
          </QueryView>
        </Panel>
        <JobList types={["import"]} empty={t("Imports appear here while they run.")} />
      </div>
    </Page>
  );
}
