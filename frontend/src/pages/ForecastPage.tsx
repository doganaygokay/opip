import { Link, useSearchParams } from "react-router";
import { ForecastForm } from "../components/ForecastForm";
import { ForecastResult } from "../components/ForecastResult";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { ActionError, Button, buttonClass, RowHeader, Table } from "../components/ui";
import { useClusters } from "../hooks/useClusters";
import { useDeleteForecast, useForecasts } from "../hooks/useForecasts";
import type { Cluster, ForecastSummary } from "../types/api";
import { choiceLabel, daysBetween, formatDays } from "../utils/forecast";
import { formatTime } from "../utils/format";
import { t } from "../i18n";

interface StoredProps {
  forecasts: ForecastSummary[];
  selected: string;
  onSelect: (id: string) => void;
}

function StoredForecasts({ forecasts, selected, onSelect }: StoredProps) {
  const remove = useDeleteForecast();
  return (
    <Panel title={t("Stored forecasts")}>
      <Table
        label={t("Stored forecasts")}
        columns={[
          t("Calculated"),
          t("Model"),
          t("Starts"),
          t("Horizon"),
          t("History"),
          t("Actions"),
        ]}
      >
        {forecasts.map((item) => {
          const time = formatTime(item.created_at);
          const name = `${choiceLabel(item.model)}, ${time}`;
          const shown = item.id === selected;
          return (
            <tr key={item.id} className="whitespace-nowrap tabular-nums">
              <RowHeader>{time}</RowHeader>
              <td>{choiceLabel(item.model)}</td>
              <td>{formatTime(item.origin)}</td>
              <td>{formatDays(item.horizon_days)}</td>
              <td>{formatDays(daysBetween(item.training_start, item.origin))}</td>
              <td className="flex gap-2">
                <Button
                  aria-label={t("Show {name}", { name })}
                  disabled={shown}
                  onClick={() => {
                    onSelect(item.id);
                  }}
                >
                  {shown ? t("Shown") : t("Show")}
                </Button>
                <Button
                  aria-label={t("Delete {name}", { name })}
                  disabled={remove.isPending}
                  onClick={() => {
                    remove.mutate(item.id, {
                      onSuccess: () => {
                        if (shown) onSelect("");
                      },
                    });
                  }}
                >
                  {t("Delete")}
                </Button>
              </td>
            </tr>
          );
        })}
      </Table>
      {remove.error && (
        <div className="px-5 py-3">
          <ActionError error={remove.error} />
        </div>
      )}
    </Panel>
  );
}

function Forecasting({ clusters, first }: { clusters: Cluster[]; first: Cluster }) {
  const [search, setSearch] = useSearchParams();
  const cluster = clusters.find(({ cluster_id }) => cluster_id === search.get("cluster")) ?? first;
  const stored = useForecasts(cluster.cluster_id);

  const change = (values: Record<string, string>) => {
    setSearch(
      (previous) => {
        const next = new URLSearchParams(previous);
        for (const [name, value] of Object.entries(values)) {
          if (value) next.set(name, value);
          else next.delete(name);
        }
        return next;
      },
      { replace: true },
    );
  };

  return (
    <div className="space-y-6">
      <Panel title={t("New forecast")}>
        <ForecastForm
          key={cluster.cluster_id}
          clusters={clusters}
          cluster={cluster}
          onClusterChange={(id) => {
            change({ cluster: id, id: "" });
          }}
          onStart={() => {
            // Without a choice the newest one is shown, so the result appears by itself.
            change({ id: "" });
          }}
        />
      </Panel>
      <QueryView query={stored} label={t("Loading forecasts")}>
        {({ items }) => {
          const id = search.get("id") ?? items[0]?.id;
          if (!id) {
            return (
              <Panel>
                <EmptyState title={t("No forecast yet")}>
                  {t(
                    "Calculate one above. It covers CPU, memory and pods together and takes a few seconds.",
                  )}
                </EmptyState>
              </Panel>
            );
          }
          return (
            <>
              <ForecastResult
                key={id}
                id={id}
                cluster={cluster}
                metric={search.get("metric") ?? ""}
                onMetricChange={(metric) => {
                  change({ metric });
                }}
              />
              {items.length > 0 && (
                <StoredForecasts
                  forecasts={items}
                  selected={id}
                  onSelect={(next) => {
                    change({ id: next });
                    if (next) window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                />
              )}
            </>
          );
        }}
      </QueryView>
    </div>
  );
}

export function ForecastPage() {
  const query = useClusters();
  return (
    <Page
      title={t("Capacity forecast")}
      actions={
        <nav aria-label={t("Kind of forecast")} className="flex gap-2">
          <span aria-current="page" className={buttonClass("primary")}>
            {t("Time series forecast")}
          </span>
          <Link to="/growth" className={buttonClass()}>
            {t("Application growth")}
          </Link>
        </nav>
      }
      description={t(
        "When demand reaches the capacity of a cluster, how certain that is, and how many worker nodes it takes.",
      )}
    >
      <QueryView query={query} label={t("Loading clusters")}>
        {({ items }) => {
          const withData = items.filter(({ active_dataset }) => active_dataset);
          const [first] = withData;
          if (first) return <Forecasting clusters={withData} first={first} />;
          return (
            <Panel>
              <EmptyState title={t("No cluster has data yet")}>
                {t(
                  "A forecast learns from stored history. Generate synthetic data or import collected files first.",
                )}
              </EmptyState>
              <div className="px-5 pb-5 sm:pl-15">
                <Link to="/synthetic" className={buttonClass("primary")}>
                  {t("Generate synthetic data")}
                </Link>
              </div>
            </Panel>
          );
        }}
      </QueryView>
    </Page>
  );
}
