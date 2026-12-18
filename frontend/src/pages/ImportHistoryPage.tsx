import { CircleCheck, CircleX } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { Button, Field, RowHeader, SourceLabel, Table } from "../components/ui";
import { useClusters } from "../hooks/useClusters";
import { useImportDetail, useImports } from "../hooks/useData";
import type { ImportBatch, ImportBatchDetail } from "../types/api";
import { formatBytes, formatCount, formatInterval, formatTime } from "../utils/format";
import { t, tm } from "../i18n";

const PAGE_SIZE = 25;
const COLUMNS = [
  t("Batch"),
  t("Cluster"),
  t("Source"),
  t("Status"),
  t("Imported"),
  t("Duplicate"),
  t("Invalid"),
  t("Finished"),
];

function BatchDetail({ batch }: { batch: ImportBatchDetail }) {
  const { files, invalid_samples: samples, records_invalid: invalid, reason } = batch;
  return (
    <div className="space-y-4">
      {reason && <p className="font-medium text-bad">{tm(reason)}</p>}
      <ul className="space-y-2">
        {files.map((file) => (
          <li key={file.path}>
            <p className="font-medium break-all">{file.path}</p>
            <p className="text-muted tabular-nums">
              {t("{size_bytes}, every {interval_seconds}, {period_start} to {period_end}", {
                size_bytes: formatBytes(file.size_bytes),
                interval_seconds: formatInterval(file.interval_seconds),
                period_start: formatTime(file.period_start),
                period_end: formatTime(file.period_end),
              })}
            </p>
          </li>
        ))}
      </ul>
      {samples.length > 0 && (
        <div>
          <p className="font-medium">
            {invalid > samples.length
              ? t("Invalid records, first {shown} of {total}", {
                  shown: samples.length,
                  total: formatCount(invalid),
                })
              : t("Invalid records")}
          </p>
          <ul className="mt-1 text-muted tabular-nums">
            {samples.map(({ file, line, reason: problem }) => (
              <li key={`${file}:${String(line)}`} className="break-all">
                {t("{file}, line {line}: {problem}", { file, line, problem: tm(problem) })}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function BatchDetailRow({ id }: { id: number }) {
  const detail = useImportDetail(id);
  return (
    <tr>
      <td colSpan={COLUMNS.length} className="bg-canvas">
        <QueryView query={detail} label={t("Loading batch")}>
          {(batch) => <BatchDetail batch={batch} />}
        </QueryView>
      </td>
    </tr>
  );
}

function BatchRows({ batch }: { batch: ImportBatch }) {
  const [open, setOpen] = useState(false);
  const good = batch.status === "imported";
  const Icon = good ? CircleCheck : CircleX;
  return (
    <>
      <tr className="tabular-nums">
        <RowHeader>
          <button
            type="button"
            aria-expanded={open}
            onClick={() => {
              setOpen(!open);
            }}
            className="text-left break-all text-observed underline-offset-4 hover:underline"
          >
            {batch.batch_id}
          </button>
        </RowHeader>
        <td className="whitespace-nowrap">{batch.cluster_id}</td>
        <td className="whitespace-nowrap">
          <SourceLabel dataset={batch.source && { kind: batch.source }} />
        </td>
        <td>
          <span
            className={`inline-flex items-center gap-1.5 font-medium ${good ? "text-ok" : "text-bad"}`}
          >
            <Icon className="size-4" aria-hidden="true" />
            {good ? t("Imported") : t("Rejected")}
          </span>
        </td>
        <td>{formatCount(batch.records_imported)}</td>
        <td>{formatCount(batch.records_duplicate)}</td>
        <td>{formatCount(batch.records_invalid)}</td>
        <td className="whitespace-nowrap">{formatTime(batch.finished_at)}</td>
      </tr>
      {open && <BatchDetailRow id={batch.id} />}
    </>
  );
}

export function ImportHistoryPage() {
  const [search, setSearch] = useSearchParams();
  const clusters = useClusters();
  const cluster = search.get("cluster") ?? "";
  const status = search.get("status") ?? "";
  const offset = Math.max(0, Math.floor(Number(search.get("offset")) || 0));
  const imports = useImports({ cluster_id: cluster, status, limit: PAGE_SIZE, offset });
  const filtered = Boolean(cluster || status);

  const change = (name: "cluster" | "status" | "offset", value: string) => {
    const next = new URLSearchParams(search);
    next.delete("offset"); // other filters start at the first page again
    if (value) next.set(name, value);
    else next.delete(name);
    setSearch(next, { replace: true });
  };

  return (
    <Page
      title={t("Import history")}
      description={t(
        "Every batch that was imported or rejected, and why. Select a batch for details.",
      )}
    >
      <div className="mb-4 flex flex-wrap gap-4">
        <div className="w-56">
          <Field label={t("Cluster")}>
            {(props) => (
              <select
                {...props}
                value={cluster}
                onChange={(event) => {
                  change("cluster", event.target.value);
                }}
              >
                <option value="">{t("All clusters")}</option>
                {clusters.data?.items.map(({ cluster_id, display_name }) => (
                  <option key={cluster_id} value={cluster_id}>
                    {display_name}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        <div className="w-44">
          <Field label={t("Status")}>
            {(props) => (
              <select
                {...props}
                value={status}
                onChange={(event) => {
                  change("status", event.target.value);
                }}
              >
                <option value="">{t("All")}</option>
                <option value="imported">{t("Imported")}</option>
                <option value="rejected">{t("Rejected")}</option>
              </select>
            )}
          </Field>
        </div>
      </div>
      <Panel>
        <QueryView query={imports} label={t("Loading import history")}>
          {({ items, total }) =>
            total === 0 ? (
              <EmptyState title={filtered ? t("No batch matches") : t("Nothing imported yet")}>
                {filtered
                  ? t("Choose other filters to see more batches.")
                  : t("Batches appear here after the first import.")}
              </EmptyState>
            ) : (
              <>
                <Table label={t("Import history")} columns={COLUMNS}>
                  {items.map((batch) => (
                    <BatchRows key={batch.id} batch={batch} />
                  ))}
                </Table>
                <div className="flex items-center justify-between gap-4 border-t border-line px-5 py-3 text-sm">
                  <span className="text-muted tabular-nums">
                    {items.length > 0
                      ? t("{first} to {last} of {total} batches", {
                          first: formatCount(offset + 1),
                          last: formatCount(offset + items.length),
                          total: formatCount(total),
                        })
                      : t("{total} batches", { total: formatCount(total) })}
                  </span>
                  <span className="flex gap-3">
                    <Button
                      disabled={offset === 0}
                      onClick={() => {
                        const previous = Math.max(0, offset - PAGE_SIZE);
                        change("offset", previous ? String(previous) : "");
                      }}
                    >
                      {t("Newer")}
                    </Button>
                    <Button
                      disabled={offset + PAGE_SIZE >= total}
                      onClick={() => {
                        change("offset", String(offset + PAGE_SIZE));
                      }}
                    >
                      {t("Older")}
                    </Button>
                  </span>
                </div>
              </>
            )
          }
        </QueryView>
      </Panel>
    </Page>
  );
}
