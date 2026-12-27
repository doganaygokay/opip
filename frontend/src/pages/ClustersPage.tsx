import { Link } from "react-router";
import { CapacityTable } from "../components/Capacity";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { buttonClass } from "../components/ui";
import { useClusters } from "../hooks/useClusters";
import { useSummaries } from "../hooks/useData";
import { t } from "../i18n";

export function ClustersPage() {
  const summaries = useSummaries();
  const clusters = useClusters();
  const groupOf = new Map(
    clusters.data?.items.map(({ cluster_id, group }) => [cluster_id, group?.name]),
  );
  return (
    <Page
      title={t("Clusters")}
      description={t(
        "Latest state of every cluster, arranged by active-active group. Groups are set in cluster management.",
      )}
      actions={
        <Link to="/clusters/_compare" className={buttonClass()}>
          {t("Compare clusters")}
        </Link>
      }
    >
      <div className="space-y-6">
        <QueryView query={summaries} label={t("Loading clusters")}>
          {(data) => {
            if (data.length === 0) {
              return (
                <Panel>
                  <EmptyState title={t("No clusters yet")}>
                    {t("Add one in cluster management, or generate synthetic data.")}
                  </EmptyState>
                </Panel>
              );
            }
            const names = [...new Set(data.map(({ cluster_id }) => groupOf.get(cluster_id) ?? ""))];
            // Clusters without a group come last.
            names.sort((a, b) => Number(!a) - Number(!b) || a.localeCompare(b));
            return names.map((name) => {
              const other = names.length > 1 ? t("Without a group") : t("All clusters");
              const title = name ? t("Group {name}", { name }) : other;
              const members = data.filter(
                ({ cluster_id }) => (groupOf.get(cluster_id) ?? "") === name,
              );
              const ids = members.map(({ cluster_id }) => cluster_id).join(",");
              return (
                <Panel key={name} title={title}>
                  <CapacityTable label={title} summaries={members} remaining />
                  {name && members.length > 1 && (
                    <p className="border-t border-line px-5 py-3 text-sm">
                      <Link
                        to={`/clusters/_compare?clusters=${ids}&metric=cpu-usage`}
                        className="font-medium text-observed underline underline-offset-4"
                      >
                        {t("Show how {name} shares its load", { name })}
                      </Link>
                    </p>
                  )}
                </Panel>
              );
            });
          }}
        </QueryView>
      </div>
    </Page>
  );
}
