import { useState } from "react";
import { Link } from "react-router";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  buttonClass,
  ConfirmDialog,
  RowHeader,
  SyntheticBadge,
  Table,
} from "../components/ui";
import { useClusters, useDeleteCluster, useSaveCluster } from "../hooks/useClusters";
import type { Cluster } from "../types/api";
import { t } from "../i18n";

const COLUMNS = [
  t("Name"),
  t("Environment"),
  t("Group"),
  "OpenShift",
  t("Data source"),
  t("Status"),
  t("Actions"),
];

function ClusterTable({ clusters }: { clusters: Cluster[] }) {
  const save = useSaveCluster();
  const remove = useDeleteCluster();
  const [selected, setSelected] = useState<Cluster>();
  const error = save.error ?? remove.error;
  return (
    <>
      <Table label={t("Configured clusters")} columns={COLUMNS}>
        {clusters.map((cluster) => (
          <tr key={cluster.id}>
            <RowHeader>
              {cluster.display_name}
              <p className="font-normal whitespace-nowrap text-muted">{cluster.cluster_id}</p>
            </RowHeader>
            <td>{cluster.environment}</td>
            <td className="whitespace-nowrap">{cluster.group?.name ?? t("None")}</td>
            <td className="tabular-nums">{cluster.openshift_version ?? t("Not set")}</td>
            <td className="break-all">{cluster.folder_path ?? <SyntheticBadge />}</td>
            <td>{cluster.enabled ? t("Enabled") : t("Disabled")}</td>
            <td>
              <div className="flex flex-wrap gap-2">
                <Link
                  to={`/settings/clusters/${cluster.cluster_id}`}
                  className={buttonClass()}
                  aria-label={t("Edit {display_name}", { display_name: cluster.display_name })}
                >
                  {t("Edit")}
                </Link>
                <Button
                  aria-label={`${cluster.enabled ? t("Disable") : t("Enable")} ${cluster.display_name}`}
                  disabled={save.isPending}
                  onClick={() => {
                    save.mutate({ id: cluster.cluster_id, input: { enabled: !cluster.enabled } });
                  }}
                >
                  {cluster.enabled ? t("Disable") : t("Enable")}
                </Button>
                {!cluster.active_dataset && (
                  <Button
                    variant="danger"
                    aria-label={t("Delete {name}", { name: cluster.display_name })}
                    disabled={remove.isPending}
                    onClick={() => {
                      setSelected(cluster);
                    }}
                  >
                    {t("Delete")}
                  </Button>
                )}
              </div>
            </td>
          </tr>
        ))}
      </Table>
      {error && (
        <div className="border-t border-line p-5">
          <ActionError error={error} />
        </div>
      )}
      {selected && (
        <ConfirmDialog
          title={t("Delete {name}?", { name: selected.display_name })}
          action={t("Delete cluster")}
          onConfirm={() => {
            remove.mutate(selected.cluster_id);
          }}
          onClose={() => {
            setSelected(undefined);
          }}
        >
          {t("It has no measurements. Its settings and import history are removed permanently.")}
        </ConfirmDialog>
      )}
    </>
  );
}

export function ClusterManagementPage() {
  const query = useClusters();
  return (
    <Page
      title={t("Cluster management")}
      description={t(
        "The clusters OPIP analyzes and where their data comes from. Disabled clusters keep their data but are not imported or counted. Only a cluster without data can be deleted.",
      )}
      actions={
        <Link to="/settings/clusters/_new" className={buttonClass("primary")}>
          {t("Add a cluster")}
        </Link>
      }
    >
      <Panel title={t("Configured clusters")}>
        <QueryView query={query} label={t("Loading clusters")}>
          {({ items }) =>
            items.length === 0 ? (
              <EmptyState title={t("No clusters yet")}>
                {t(
                  "Add a cluster that reads collected files. Generating synthetic data adds its own clusters.",
                )}
              </EmptyState>
            ) : (
              <ClusterTable clusters={items} />
            )
          }
        </QueryView>
      </Panel>
    </Page>
  );
}
