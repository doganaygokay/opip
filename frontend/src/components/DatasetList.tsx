import { useState } from "react";
import { useDatasets, useDeleteDataset } from "../hooks/useData";
import { isActive, useJobs } from "../hooks/useJobs";
import type { SyntheticDataset } from "../types/api";
import { formatCount, formatTime } from "../utils/format";
import { EmptyState, QueryView } from "./QueryState";
import { ActionError, Button, ConfirmDialog, RowHeader, SyntheticBadge, Table } from "./ui";
import { plural, t } from "../i18n";

const STATUS = {
  queued: t("Waiting"),
  running: t("Generating"),
  completed: t("Complete"),
  failed: t("Failed, incomplete"),
  cancelled: t("Cancelled, incomplete"),
};
const COLUMNS = [
  t("Dataset"),
  t("History"),
  t("Seed"),
  t("Status"),
  t("Records"),
  t("Shown for"),
  t("Actions"),
];

interface DatasetListProps {
  onReuse: (dataset: SyntheticDataset) => void;
}

export function DatasetList({ onReuse }: DatasetListProps) {
  const datasets = useDatasets();
  const { data: jobs } = useJobs();
  const remove = useDeleteDataset();
  const [selected, setSelected] = useState<SyntheticDataset>();
  // Jobs are polled more often than the list itself.
  const jobOf = (dataset: SyntheticDataset) =>
    jobs?.find((job) => job.id === dataset.job?.id) ?? dataset.job;
  return (
    <QueryView query={datasets} label={t("Loading datasets")}>
      {(data) => {
        if (data.length === 0) {
          return (
            <EmptyState title={t("No synthetic datasets yet")}>
              {t("Choose a scenario above and generate the first one.")}
            </EmptyState>
          );
        }
        return (
          <>
            <Table label={t("Synthetic datasets")} columns={COLUMNS}>
              {data.map((dataset) => {
                const job = jobOf(dataset);
                const { days, seed, end_at } = dataset.parameters;
                return (
                  <tr key={dataset.uid} className="align-top">
                    <RowHeader>
                      {dataset.name}
                      <p className="mt-1 flex flex-wrap items-center gap-2 font-normal text-muted">
                        <SyntheticBadge /> {formatTime(dataset.created_at)}
                      </p>
                    </RowHeader>
                    <td className="whitespace-nowrap tabular-nums">
                      {plural(days, "{count} day", "{count} days")}
                      {end_at && (
                        <p className="text-muted">
                          {t("until {time}", { time: formatTime(end_at) })}
                        </p>
                      )}
                    </td>
                    <td className="tabular-nums">{seed}</td>
                    <td>{job ? STATUS[job.status] : t("Complete")}</td>
                    <td className="tabular-nums">{formatCount(dataset.records)}</td>
                    <td className="whitespace-pre">
                      {dataset.active_for.join("\n") || t("No cluster")}
                    </td>
                    <td>
                      <div className="flex gap-2">
                        <Button
                          aria-label={t("Use settings of {name}", { name: dataset.name })}
                          onClick={() => {
                            onReuse(dataset);
                          }}
                        >
                          {t("Use settings")}
                        </Button>
                        <Button
                          variant="danger"
                          aria-label={t("Delete {name}", { name: dataset.name })}
                          disabled={remove.isPending || (job ? isActive(job) : false)}
                          onClick={() => {
                            setSelected(dataset);
                          }}
                        >
                          {t("Delete")}
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </Table>
            {remove.error && (
              <div className="border-t border-line p-5">
                <ActionError error={remove.error} />
              </div>
            )}
            {selected && (
              <ConfirmDialog
                title={t("Delete {name}?", { name: selected.name })}
                action={t("Delete dataset")}
                onConfirm={() => {
                  remove.mutate(selected.uid);
                }}
                onClose={() => {
                  setSelected(undefined);
                }}
              >
                {t(
                  "Its files and database records are removed permanently. The same settings and seed can generate it again. Real data is not affected.",
                )}
              </ConfirmDialog>
            )}
          </>
        );
      }}
    </QueryView>
  );
}
