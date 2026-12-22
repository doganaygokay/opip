import { type SubmitEvent, useState } from "react";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  ConfirmDialog,
  Facts,
  Field,
  RowHeader,
  SyntheticBadge,
  Table,
} from "../components/ui";
import { useCan } from "../hooks/useAccess";
import { useClusters } from "../hooks/useClusters";
import {
  useDeletePool,
  useDeleteSnapshot,
  useImportSnapshots,
  usePoolForecast,
  usePools,
  useSaveSnapshot,
  useSavePool,
  useSnapshots,
} from "../hooks/useGrowth";
import type { Pool, PoolComparison, PoolInput } from "../types/api";
import { lines } from "../utils/access";
import { formatCount, formatTime } from "../utils/format";
import { crossingText, parseAssigned, requestText } from "../utils/growth";
import { plural, t } from "../i18n";

interface PoolValues {
  name: string;
  zone: string;
  description: string;
  clusters: string[];
  cidrs: string;
  ranges: string;
  excluded: string;
  reserved: string;
  other: string;
  validFrom: string;
  planning: string;
  reserve: string;
  lead: string;
  alarms: string;
  rate: string;
}

const EMPTY: PoolValues = {
  name: "",
  zone: "",
  description: "",
  clusters: [],
  cidrs: "",
  ranges: "",
  excluded: "",
  reserved: "",
  other: "",
  validFrom: "",
  planning: "80",
  reserve: "0",
  lead: "30",
  alarms: "70, 80, 90, 100",
  rate: "",
};

function toValues(pool: Pool): PoolValues {
  const version = pool.versions[pool.versions.length - 1];
  const join = (items: string[] | undefined) => (items ?? []).join("\n");
  return {
    name: pool.name,
    zone: pool.network_zone ?? "",
    description: pool.description ?? "",
    clusters: pool.clusters,
    cidrs: join(version?.cidrs),
    ranges: join(version?.ranges),
    excluded: join(version?.excluded),
    reserved: join(version?.reserved),
    other: join(version?.other_systems),
    validFrom: "",
    planning: String(pool.planning_pct),
    reserve: String(pool.reserve_pct),
    lead: String(pool.lead_days),
    alarms: pool.alarm_pcts.join(", "),
    rate: pool.manual_rate_per_day === null ? "" : String(pool.manual_rate_per_day),
  };
}

function toInput(values: PoolValues): PoolInput {
  const whole = (text: string, fallback: number) => {
    const value = Number(text);
    return text.trim() === "" || !Number.isFinite(value) ? fallback : value;
  };
  return {
    name: values.name.trim(),
    network_zone: values.zone.trim() || null,
    description: values.description.trim() || null,
    enabled: true,
    clusters: values.clusters,
    planning_pct: whole(values.planning, 80),
    reserve_pct: whole(values.reserve, 0),
    lead_days: whole(values.lead, 30),
    alarm_pcts: lines(values.alarms).map(Number).filter(Number.isFinite),
    manual_rate_per_day: values.rate.trim() === "" ? null : Number(values.rate.replace(",", ".")),
    addresses: {
      cidrs: lines(values.cidrs),
      ranges: lines(values.ranges),
      excluded: lines(values.excluded),
      reserved: lines(values.reserved),
      other_systems: lines(values.other),
      valid_from: values.validFrom ? new Date(values.validFrom).toISOString() : null,
    },
  };
}

function Text({
  label,
  hint,
  value,
  onChange,
  rows = 3,
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
}) {
  return (
    <Field label={label} hint={hint}>
      {(props) => (
        <textarea
          {...props}
          rows={rows}
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      )}
    </Field>
  );
}

function PoolForm({ pool, onDone }: { pool: Pool | null; onDone: () => void }) {
  const [values, setValues] = useState(() => (pool ? toValues(pool) : EMPTY));
  const clusters = useClusters();
  const save = useSavePool();
  const set = (changes: Partial<PoolValues>) => {
    setValues((previous) => ({ ...previous, ...changes }));
  };
  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    save.mutate({ id: pool?.id ?? null, body: toInput(values) }, { onSuccess: onDone });
  };
  const entries = t("One a line: a CIDR, a start-end range or one address.");
  return (
    <Panel title={pool ? t("Change {name}", { name: pool.name }) : t("New pool")}>
      <form onSubmit={submit} className="space-y-5 p-5">
        <div className="grid gap-4 sm:grid-cols-3">
          <Text
            label={t("Name")}
            rows={1}
            value={values.name}
            onChange={(name) => {
              set({ name });
            }}
          />
          <Text
            label={t("Network zone")}
            rows={1}
            value={values.zone}
            onChange={(zone) => {
              set({ zone });
            }}
          />
          <Text
            label={t("Description")}
            rows={1}
            value={values.description}
            onChange={(description) => {
              set({ description });
            }}
          />
        </div>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">
            {t("Clusters that draw from the pool")}
          </legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {clusters.data?.items.map((item) => (
              <label key={item.cluster_id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={values.clusters.includes(item.cluster_id)}
                  onChange={(event) => {
                    set({
                      clusters: event.target.checked
                        ? [...values.clusters, item.cluster_id]
                        : values.clusters.filter((slug) => slug !== item.cluster_id),
                    });
                  }}
                />
                {item.display_name} ({item.cluster_id})
              </label>
            ))}
          </div>
          <p className="mt-1 text-sm text-muted">
            {t(
              "Several clusters share one pool: their addresses are counted once. Synthetic and real clusters never share one.",
            )}
          </p>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-3">
          <Text
            label={t("Egress networks (CIDR)")}
            hint={t("Included ranges must lie inside them.")}
            value={values.cidrs}
            onChange={(cidrs) => {
              set({ cidrs });
            }}
          />
          <Text
            label={t("Included ranges")}
            hint={entries}
            value={values.ranges}
            onChange={(ranges) => {
              set({ ranges });
            }}
          />
          <Text
            label={t("Excluded addresses")}
            hint={t("Gateway, VIPs, node addresses: only what is listed is taken off.")}
            value={values.excluded}
            onChange={(excluded) => {
              set({ excluded });
            }}
          />
          <Text
            label={t("Reserved")}
            hint={entries}
            value={values.reserved}
            onChange={(reserved) => {
              set({ reserved });
            }}
          />
          <Text
            label={t("Given to other systems")}
            hint={entries}
            value={values.other}
            onChange={(other) => {
              set({ other });
            }}
          />
          <Field
            label={t("Valid from")}
            hint={t(
              "Empty: now. A later time plans an extension; a change of addresses is a new version.",
            )}
          >
            {(props) => (
              <input
                {...props}
                type="datetime-local"
                value={values.validFrom}
                onChange={(event) => {
                  set({ validFrom: event.target.value });
                }}
              />
            )}
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-5">
          <Text
            label={t("Planning threshold (%)")}
            rows={1}
            value={values.planning}
            onChange={(planning) => {
              set({ planning });
            }}
          />
          <Text
            label={t("Safety reserve (%)")}
            rows={1}
            value={values.reserve}
            onChange={(reserve) => {
              set({ reserve });
            }}
          />
          <Text
            label={t("Days to get a new block")}
            rows={1}
            value={values.lead}
            onChange={(lead) => {
              set({ lead });
            }}
          />
          <Text
            label={t("Alarm thresholds (%)")}
            rows={1}
            value={values.alarms}
            onChange={(alarms) => {
              set({ alarms });
            }}
          />
          <Text
            label={t("Net addresses a day, by hand")}
            hint={t("Used only while snapshots give no rate.")}
            rows={1}
            value={values.rate}
            onChange={(rate) => {
              set({ rate });
            }}
          />
        </div>
        <div className="flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={save.isPending}>
            {t("Save")}
          </Button>
          <Button onClick={onDone}>{t("Cancel")}</Button>
          <ActionError error={save.error} />
        </div>
      </form>
    </Panel>
  );
}

function SnapshotForm({ pool }: { pool: Pool }) {
  const save = useSaveSnapshot();
  const upload = useImportSnapshots();
  const [cluster, setCluster] = useState(pool.clusters[0] ?? "");
  const [takenAt, setTakenAt] = useState("");
  const [complete, setComplete] = useState(true);
  const [requested, setRequested] = useState("");
  const [assigned, setAssigned] = useState("");
  const [csv, setCsv] = useState("");
  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    save.mutate(
      {
        id: pool.id,
        body: {
          cluster_id: cluster,
          taken_at: new Date(takenAt || Date.now()).toISOString(),
          complete,
          requested: lines(requested),
          assigned: parseAssigned(assigned),
          note: null,
        },
      },
      {
        onSuccess: () => {
          setRequested("");
          setAssigned("");
        },
      },
    );
  };
  return (
    <div className="grid gap-6 p-5 lg:grid-cols-2">
      <form onSubmit={submit} className="space-y-4">
        <p className="font-medium">{t("Enter a snapshot")}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("Cluster")}>
            {(props) => (
              <select
                {...props}
                value={cluster}
                onChange={(event) => {
                  setCluster(event.target.value);
                }}
              >
                {pool.clusters.map((slug) => (
                  <option key={slug} value={slug}>
                    {slug}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label={t("Taken at")} hint={t("Empty: now.")}>
            {(props) => (
              <input
                {...props}
                type="datetime-local"
                value={takenAt}
                onChange={(event) => {
                  setTakenAt(event.target.value);
                }}
              />
            )}
          </Field>
        </div>
        <Text
          label={t("Requested (spec.egressIPs)")}
          hint={t("One address a line.")}
          value={requested}
          onChange={setRequested}
        />
        <Text
          label={t("Assigned (status.items)")}
          hint={t("One a line: address, then node.")}
          value={assigned}
          onChange={setAssigned}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={complete}
            onChange={(event) => {
              setComplete(event.target.checked);
            }}
          />
          {t("The list is complete")}
        </label>
        <p className="text-sm text-muted">
          {t(
            "An incomplete list is kept but never read as returned addresses. The same cluster and time again replaces the snapshot.",
          )}
        </p>
        <Button type="submit" variant="primary" disabled={save.isPending || !cluster}>
          {t("Save the snapshot")}
        </Button>
        <ActionError error={save.error} />
      </form>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          upload.mutate(
            { id: pool.id, text: csv },
            {
              onSuccess: () => {
                setCsv("");
              },
            },
          );
        }}
        className="space-y-4"
      >
        <p className="font-medium">{t("Import a CSV prepared in-house")}</p>
        <Text
          label={t("Lines")}
          hint={t(
            "cluster_id,taken_at,address,state,node; state is requested or assigned, the time with its zone.",
          )}
          rows={8}
          value={csv}
          onChange={setCsv}
        />
        <Button type="submit" disabled={upload.isPending || !csv.trim()}>
          {t("Import")}
        </Button>
        <ActionError error={upload.error} />
      </form>
    </div>
  );
}

function Snapshots({ pool, editable }: { pool: Pool; editable: boolean }) {
  const query = useSnapshots(pool.id);
  const remove = useDeleteSnapshot();
  return (
    <Panel title={t("Snapshots")}>
      <QueryView query={query} label={t("Loading snapshots")}>
        {(items) =>
          items.length === 0 ? (
            <p className="p-5 text-sm text-muted">{t("No snapshot yet.")}</p>
          ) : (
            <Table
              label={t("Snapshots")}
              columns={[
                t("Taken at"),
                t("Cluster"),
                t("Source"),
                t("Requested"),
                t("Assigned"),
                t("Complete"),
                t("Actions"),
              ]}
            >
              {items.slice(0, 50).map((item) => (
                <tr key={item.id} className="tabular-nums">
                  <RowHeader>{formatTime(item.taken_at)}</RowHeader>
                  <td>{item.cluster_id}</td>
                  <td>
                    {item.source === "csv"
                      ? "CSV"
                      : item.source === "manual"
                        ? t("By hand")
                        : t("Collector")}
                  </td>
                  <td>{formatCount(item.requested)}</td>
                  <td>{formatCount(item.assigned)}</td>
                  <td>{item.complete ? t("Yes") : t("No")}</td>
                  <td>
                    {editable && (
                      <Button
                        aria-label={t("Delete the snapshot of {time}", {
                          time: formatTime(item.taken_at),
                        })}
                        disabled={remove.isPending}
                        onClick={() => {
                          remove.mutate({ id: pool.id, snapshotId: item.id });
                        }}
                      >
                        {t("Delete")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )
        }
      </QueryView>
      {editable && <SnapshotForm pool={pool} />}
    </Panel>
  );
}

const SOURCE_LABELS = {
  snapshots: t("Snapshots"),
  manual: t("Entered by hand"),
  groups: t("New groups × addresses per group"),
  none: t("No rate known"),
};

function PoolForecastPanel({ pool }: { pool: Pool }) {
  const [inputs, setInputs] = useState({
    groups: "",
    perGroup: "",
    existing: "",
    reclaimed: "",
  });
  const parse = (text: string) => (text.trim() === "" ? undefined : Number(text.replace(",", ".")));
  const comparison: PoolComparison = {
    new_groups_per_month: parse(inputs.groups),
    ips_per_new_group: parse(inputs.perGroup),
    existing_groups_ips_per_month: parse(inputs.existing),
    reclaimed_per_month: parse(inputs.reclaimed),
  };
  const query = usePoolForecast(pool.id, comparison);
  const field = (key: keyof typeof inputs, label: string) => (
    <Field label={label}>
      {(props) => (
        <input
          {...props}
          inputMode="decimal"
          value={inputs[key]}
          onChange={(event) => {
            setInputs((previous) => ({
              ...previous,
              [key]: event.target.value,
            }));
          }}
        />
      )}
    </Field>
  );
  return (
    <Panel title={t("When {name} runs out", { name: pool.name })}>
      <QueryView query={query} label={t("Calculating")}>
        {(result) => {
          const occupancy = result.occupancy;
          if (!occupancy || !result.origin) {
            return (
              <EmptyState title={t("No complete snapshot of every cluster yet")}>
                {result.clusters_without_snapshot.length
                  ? t("Missing: {list}. Enter a snapshot or import a CSV below.", {
                      list: result.clusters_without_snapshot.join(", "),
                    })
                  : t("Enter a complete snapshot or import a CSV below.")}
              </EmptyState>
            );
          }
          return (
            <>
              <Facts
                items={[
                  [t("Newest complete snapshot"), formatTime(result.origin)],
                  [t("Usable addresses"), occupancy.capacity],
                  [t("Taken"), formatCount(occupancy.occupied)],
                  [t("Free as OPIP sees it"), occupancy.free],
                  [t("Requested"), formatCount(occupancy.requested)],
                  [t("Assigned to a node"), formatCount(occupancy.assigned)],
                  [t("Requested, not assigned"), formatCount(occupancy.requested_not_assigned)],
                  [t("Only in status"), formatCount(occupancy.status_only)],
                  [
                    t("Seen in snapshots"),
                    t("{given} given, {returned} returned in {days}", {
                      given: formatCount(result.flow.given),
                      returned: formatCount(result.flow.returned),
                      days: plural(Math.round(result.flow.days), "{count} day", "{count} days"),
                    }),
                  ],
                  [
                    t("Outside the pool or reserved"),
                    occupancy.outside.length ? occupancy.outside.join(", ") : t("None"),
                  ],
                ]}
              />
              <p className="px-5 pb-4 text-sm text-muted">
                {t(
                  "Requested but not assigned addresses stay taken. A node change is no allocation. Addresses given and taken back between two snapshots are not seen, so the flow is a lower bound. Without an IPAM, free means free as OPIP sees it, not a promise. Dates count from the newest snapshot, not from today.",
                )}
              </p>
              <div className="grid gap-4 border-t border-line p-5 sm:grid-cols-4">
                {field("groups", t("New groups a month"))}
                {field("perGroup", t("New unique addresses per new group"))}
                {field("existing", t("New addresses of existing groups a month"))}
                {field("reclaimed", t("Addresses reclaimed a month"))}
              </div>
              <Table
                label={t("Thresholds of {name}", { name: pool.name })}
                columns={[
                  t("Rate"),
                  t("Net a day"),
                  ...pool.alarm_pcts.map((pct) => `${String(pct)}%`),
                  t("Planning limit"),
                  t("Latest request"),
                ]}
              >
                {result.cases.map((item) => (
                  <tr key={item.name}>
                    <RowHeader>{SOURCE_LABELS[item.source]}</RowHeader>
                    <td className="tabular-nums">
                      {item.net_per_day === null ? t("Unknown") : item.net_per_day.toFixed(2)}
                    </td>
                    {item.crossings.map((crossing) => (
                      <td key={crossing.pct}>{crossingText(crossing, 365)}</td>
                    ))}
                    <td>{crossingText(item.planning, 365)}</td>
                    <td className={item.planning.overdue ? "font-medium text-bad" : ""}>
                      {item.planning.status === "no_data"
                        ? t("Unknown")
                        : requestText(item.planning)}
                    </td>
                  </tr>
                ))}
              </Table>
              <p className="px-5 py-3 text-sm text-muted">
                {t(
                  "The two rates are alternatives and are never added. No application is assumed to need an address of its own.",
                )}
              </p>
            </>
          );
        }}
      </QueryView>
    </Panel>
  );
}

function PoolList({
  pools,
  editable,
  shown,
  onShow,
  onEdit,
}: {
  pools: Pool[];
  editable: boolean;
  shown: number | null;
  onShow: (id: number) => void;
  onEdit: (pool: Pool) => void;
}) {
  const remove = useDeletePool();
  const [deleting, setDeleting] = useState<Pool | null>(null);
  return (
    <Panel title={t("Pools")}>
      <Table
        label={t("Pools")}
        columns={[
          t("Name"),
          t("Network zone"),
          t("Clusters"),
          t("Usable addresses"),
          t("Snapshots"),
          t("Actions"),
        ]}
      >
        {pools.map((pool) => {
          const version = pool.versions[pool.versions.length - 1];
          return (
            <tr key={pool.id}>
              <RowHeader>
                {pool.name} {pool.synthetic && <SyntheticBadge />}
              </RowHeader>
              <td>{pool.network_zone ?? t("None")}</td>
              <td>{pool.clusters.join(", ")}</td>
              <td className="tabular-nums">{version?.capacity ?? t("Unknown")}</td>
              <td className="tabular-nums">{formatCount(pool.snapshots)}</td>
              <td className="flex gap-2">
                <Button
                  disabled={shown === pool.id}
                  onClick={() => {
                    onShow(pool.id);
                  }}
                >
                  {shown === pool.id ? t("Shown") : t("Show")}
                </Button>
                {editable && (
                  <Button
                    onClick={() => {
                      onEdit(pool);
                    }}
                  >
                    {t("Change")}
                  </Button>
                )}
                {editable && (
                  <Button
                    onClick={() => {
                      setDeleting(pool);
                    }}
                  >
                    {t("Delete")}
                  </Button>
                )}
              </td>
            </tr>
          );
        })}
      </Table>
      <ActionError error={remove.error} />
      {deleting && (
        <ConfirmDialog
          title={t("Delete {name}?", { name: deleting.name })}
          action={t("Delete")}
          onConfirm={() => {
            remove.mutate(deleting.id);
            setDeleting(null);
          }}
          onClose={() => {
            setDeleting(null);
          }}
        >
          {t("Its versions and snapshots are deleted too. Nothing changes on any cluster.")}
        </ConfirmDialog>
      )}
    </Panel>
  );
}

export function NetworkPage() {
  const can = useCan();
  const editable = can("network.manage");
  const query = usePools();
  const [editing, setEditing] = useState<Pool | "new" | null>(null);
  const [shown, setShown] = useState<number | null>(null);
  return (
    <Page
      title={t("EgressIP pools")}
      description={t(
        "Addresses that clusters may use as egress IPs, entered by hand, and when they run out. OPIP never assigns an address and never reads a cluster for this.",
      )}
      actions={
        editable && editing === null ? (
          <Button
            variant="primary"
            onClick={() => {
              setEditing("new");
            }}
          >
            {t("New pool")}
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-6">
        {editing !== null && (
          <PoolForm
            key={editing === "new" ? "new" : editing.id}
            pool={editing === "new" ? null : editing}
            onDone={() => {
              setEditing(null);
            }}
          />
        )}
        <QueryView query={query} label={t("Loading pools")}>
          {(pools) => {
            if (pools.length === 0) {
              return (
                <Panel>
                  <EmptyState title={t("No pool yet")}>
                    {t(
                      "Enter the egress networks and ranges of a cluster. Pod and service networks are never counted as egress addresses.",
                    )}
                  </EmptyState>
                </Panel>
              );
            }
            const selected = pools.find((pool) => pool.id === shown) ?? pools[0];
            return (
              <>
                <PoolList
                  pools={pools}
                  editable={editable}
                  shown={selected?.id ?? null}
                  onShow={setShown}
                  onEdit={setEditing}
                />
                {selected && (
                  <>
                    <PoolForecastPanel key={selected.id} pool={selected} />
                    <Snapshots pool={selected} editable={editable} />
                  </>
                )}
              </>
            );
          }}
        </QueryView>
      </div>
    </Page>
  );
}
