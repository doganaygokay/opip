import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useClusters } from "../hooks/useClusters";
import type { Cluster } from "../types/api";
import { Panel } from "./Page";
import { EmptyState, QueryView } from "./QueryState";
import { buttonClass, Field } from "./ui";
import { t } from "../i18n";

interface WithClusterProps {
  /** Why data is needed, shown while no cluster has any. */
  purpose: string;
  children: (cluster: Cluster, picker: ReactNode) => ReactNode;
}

/** Lets the user pick one of the clusters that have data. The choice is part of the address. */
export function WithCluster({ purpose, children }: WithClusterProps) {
  const query = useClusters();
  const [search, setSearch] = useSearchParams();
  return (
    <QueryView query={query} label={t("Loading clusters")}>
      {({ items }) => {
        const withData = items.filter(({ active_dataset }) => active_dataset);
        const wanted = search.get("cluster");
        const cluster = withData.find(({ cluster_id }) => cluster_id === wanted) ?? withData[0];
        if (!cluster) {
          return (
            <Panel>
              <EmptyState title={t("No cluster has data yet")}>
                {t("{purpose} Generate synthetic data or import collected files first.", {
                  purpose,
                })}
              </EmptyState>
              <div className="px-5 pb-5 sm:pl-15">
                <Link to="/synthetic" className={buttonClass("primary")}>
                  {t("Generate synthetic data")}
                </Link>
              </div>
            </Panel>
          );
        }
        return children(
          cluster,
          <div className="w-64">
            <Field label={t("Cluster")}>
              {(props) => (
                <select
                  {...props}
                  value={cluster.cluster_id}
                  onChange={(event) => {
                    setSearch({ cluster: event.target.value }, { replace: true });
                  }}
                >
                  {withData.map(({ cluster_id, display_name }) => (
                    <option key={cluster_id} value={cluster_id}>
                      {display_name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>,
        );
      }}
    </QueryView>
  );
}
