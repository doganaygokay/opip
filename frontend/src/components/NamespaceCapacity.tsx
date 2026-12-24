import { useState } from "react";
import { Panel } from "./Page";
import { QueryView } from "./QueryState";
import { Facts, Field, RowHeader, SourceLabel, Table } from "./ui";
import { useNamespaceCapacity } from "../hooks/useGrowth";
import type { Cluster, NamespaceRate, NamespaceView } from "../types/api";
import { UNITS } from "../utils/charts";
import { formatCount, formatDate, formatTime, formatWholePercent } from "../utils/format";
import {
  crossingText,
  formatAmount,
  HORIZON_DAYS,
  RESOURCE_LABELS,
  rateText,
  rateFor,
} from "../utils/growth";
import { plural, t } from "../i18n";

const WINDOWS = [30, 90, 180, 365];

function Rates({ view }: { view: NamespaceView }) {
  const row = (label: string, rates: NamespaceRate[]) => (
    <tr className="tabular-nums">
      <RowHeader>{label}</RowHeader>
      {WINDOWS.map((window) => {
        const found = rates.find((item) => item.window_days === window);
        return <td key={window}>{found ? rateText(found) : t("Unknown")}</td>;
      })}
    </tr>
  );
  return (
    <Table
      label={t("Openings and closings")}
      columns={[
        t("Per month"),
        ...WINDOWS.map((window) =>
          plural(window, "Last {count} day", "Last {count} days", {
            count: formatCount(window),
          }),
        ),
      ]}
    >
      {row(t("New namespaces"), view.openings)}
      {row(t("New groups"), view.group_openings)}
      {row(t("Closed namespaces"), view.closings)}
    </Table>
  );
}

function Rooms({ view }: { view: NamespaceView }) {
  return (
    <Table
      label={t("Room for namespaces")}
      columns={[
        t("Resource"),
        t("Requested now"),
        t("Capacity"),
        t("Planning limit"),
        t("Per namespace, mean"),
        t("Namespaces that fit"),
        t("Planning limit reached"),
        t("Capacity full"),
      ]}
    >
      {view.rooms.map((room) => (
        <tr key={room.resource} className="tabular-nums">
          <RowHeader>{RESOURCE_LABELS[room.resource]}</RowHeader>
          <td>{formatAmount(room.unit, room.present)}</td>
          <td>{formatAmount(room.unit, room.capacity)}</td>
          <td>{formatAmount(room.unit, room.limit)}</td>
          <td>{formatAmount(room.unit, room.per_namespace)}</td>
          <td>{room.fits === null ? t("Unknown") : formatCount(room.fits)}</td>
          <td>{crossingText(room.planning, HORIZON_DAYS)}</td>
          <td>{crossingText(room.full, HORIZON_DAYS)}</td>
        </tr>
      ))}
    </Table>
  );
}

function Inventory({ view }: { view: NamespaceView }) {
  const amount = (value: number | null | undefined, unit: "cores" | "bytes" | "count") =>
    value === null || value === undefined ? t("Unknown") : UNITS[unit].format(value);
  return (
    <details className="border-t border-line">
      <summary className="cursor-pointer px-5 py-3 font-medium">
        {t("All namespaces ({count})", {
          count: formatCount(view.namespaces.length),
        })}
      </summary>
      <Table
        label={t("Namespaces")}
        columns={[
          t("Namespace"),
          t("Group"),
          t("Created"),
          t("Age"),
          t("Status"),
          t("CPU request, mean"),
          t("Memory request, mean"),
          t("Running pods, mean"),
        ]}
      >
        {view.namespaces.map((item) => (
          <tr key={`${item.namespace}-${item.created}`} className="tabular-nums">
            <RowHeader>{item.namespace}</RowHeader>
            <td>{item.group ? `${item.group} (${item.environment ?? ""})` : t("None")}</td>
            <td className="whitespace-nowrap">{formatDate(item.created)}</td>
            <td>
              {plural(Math.floor(item.age_days), "{count} day", "{count} days", {
                count: formatCount(Math.floor(item.age_days)),
              })}
            </td>
            <td>
              {item.closed
                ? t("Deleted after {time}", {
                    time: formatTime(item.last_seen),
                  })
                : t("Exists")}
            </td>
            <td>{amount(item.consumption.cpu_request, "cores")}</td>
            <td>{amount(item.consumption.memory_request, "bytes")}</td>
            <td>{amount(item.consumption.pods, "count")}</td>
          </tr>
        ))}
      </Table>
    </details>
  );
}

function Summary({ view }: { view: NamespaceView }) {
  const { fit } = view;
  const opened = rateFor(view.openings, view.window_days);
  const limiting = fit.limited_by
    ? view.rooms.find((room) => room.resource === fit.limited_by)
    : null;
  return (
    <div className="space-y-2 px-5 pb-4 text-sm">
      <p className="font-medium">
        {fit.namespaces === null || !fit.limited_by
          ? t(
              "How many more namespaces fit is not known: no resource has a measured namespace size.",
            )
          : t("{count} more namespaces fit below the planning limit; {resource} runs out first.", {
              count: formatCount(fit.namespaces),
              resource: RESOURCE_LABELS[fit.limited_by],
            })}
        {fit.conditional && ` ${t("A resource without measurements may be tighter.")}`}
      </p>
      {limiting && opened?.per_day !== null && opened && (
        <p>
          {t("At {rate} new namespaces a month, the planning limit is reached: {when}.", {
            rate: rateText(opened),
            when: crossingText(limiting.planning, HORIZON_DAYS),
          })}
        </p>
      )}
      {view.closings_assumed && view.source === "inventory" && (
        <p className="text-muted">
          {t(
            "Closings are known only since {date}, less than the window: they count as zero, so the date may come too early.",
            {
              date: view.inventory_since ? formatTime(view.inventory_since) : t("Unknown"),
            },
          )}
        </p>
      )}
    </div>
  );
}

export function NamespaceCapacity({ cluster, days }: { cluster: Cluster; days: number }) {
  const [window, setWindow] = useState(90);
  const query = useNamespaceCapacity(cluster.cluster_id, {
    days,
    window_days: window,
    threshold_pct: cluster.cpu_warning_pct,
    reserve_pct: 0,
  });
  return (
    <Panel title={t("Namespace capacity")}>
      <QueryView query={query} label={t("Calculating namespace capacity.")}>
        {(view) => (
          <>
            <div className="flex flex-wrap items-end gap-4 px-5 pt-4">
              <div className="w-48">
                <Field label={t("Rate from")}>
                  {(props) => (
                    <select
                      {...props}
                      value={window}
                      onChange={(event) => {
                        setWindow(Number(event.target.value));
                      }}
                    >
                      {WINDOWS.map((item) => (
                        <option key={item} value={item}>
                          {plural(item, "Last {count} day", "Last {count} days", {
                            count: formatCount(item),
                          })}
                        </option>
                      ))}
                    </select>
                  )}
                </Field>
              </div>
            </div>
            <Facts
              items={[
                [t("Data"), <SourceLabel key="source" dataset={view.dataset} />],
                [
                  t("Namespaces that exist"),
                  view.source === "inventory" ? formatCount(view.existing) : t("Unknown"),
                ],
                [
                  t("Inventory since"),
                  view.inventory_since ? formatTime(view.inventory_since) : t("Not collected yet"),
                ],
                [t("Planning threshold"), formatWholePercent(view.threshold_pct)],
              ]}
            />
            {view.source === "none" && (
              <p role="status" className="px-5 pb-3 text-sm font-medium">
                {t(
                  "Creation times are not collected yet: the collector needs data contract 1.2. Until then the room below uses the namespaces seen in the metrics, and no date can be given.",
                )}
              </p>
            )}
            {view.partial && (
              <p className="px-5 pb-3 text-sm font-medium">
                {t(
                  "Partial view: you see the namespaces of your role only, and the totals cover them only.",
                )}
              </p>
            )}
            <Summary view={view} />
            {view.source === "inventory" && <Rates view={view} />}
            <Rooms view={view} />
            <p className="px-5 py-4 text-sm text-muted">
              {t(
                "Source: creation times from the cluster (metadata.creationTimestamp), capacity of the worker nodes, and per namespace the mean of its concurrent total over the period of the page. Namespaces deleted before collection began are not known, so the opening rate describes the namespaces that exist; the oldest one starts the history. Days count from the newest measurement ({time}). Empty namespaces have no measurements and are left out of the mean, never counted as zero.",
                { time: view.origin ? formatTime(view.origin) : t("Unknown") },
              )}
            </p>
            {view.namespaces.length > 0 && <Inventory view={view} />}
          </>
        )}
      </QueryView>
    </Panel>
  );
}
