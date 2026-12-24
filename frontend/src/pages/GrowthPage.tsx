import { type SubmitEvent, type ReactNode, useState } from "react";
import { Link } from "react-router";
import { LinePanel } from "../components/LinePanel";
import { NamespaceCapacity } from "../components/NamespaceCapacity";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  buttonClass,
  Facts,
  Field,
  RowHeader,
  SourceLabel,
  Table,
} from "../components/ui";
import { WithCluster } from "../components/WithCluster";
import { useCan } from "../hooks/useAccess";
import { useForecastChart, useForecasts } from "../hooks/useForecasts";
import {
  useDeleteMapping,
  useGroups,
  useMappings,
  useSaveMapping,
  useScenario,
} from "../hooks/useGrowth";
import { useHistory } from "../hooks/useHistory";
import { api } from "../services/api";
import type {
  CaseName,
  Cluster,
  Environment,
  GroupView,
  GrowthResource,
  ScenarioInput,
  ScenarioResult,
} from "../types/api";
import { UNITS } from "../utils/charts";
import { formatCount, formatCoverage, formatDate, formatTime } from "../utils/format";
import {
  CASE_LABELS,
  crossingText,
  DEMAND_METRIC,
  formatAmount,
  RESOURCE_LABELS,
  requestText,
  scenarioChart,
  typicalGroup,
} from "../utils/growth";
import { plural, t } from "../i18n";

const ENVIRONMENTS: Environment[] = ["dev", "test", "uat", "preprod"];
const PERIODS = [7, 30, 90];
const CASES: CaseName[] = ["low", "base", "high"];
const GIB = 1024 ** 3;

function Tabs() {
  return (
    <nav aria-label={t("Kind of forecast")} className="flex gap-2">
      <Link to="/forecast" className={buttonClass()}>
        {t("Time series forecast")}
      </Link>
      <span aria-current="page" className={buttonClass("primary")}>
        {t("Application growth")}
      </span>
    </nav>
  );
}

function GroupTable({ view }: { view: GroupView }) {
  if (view.groups.length === 0) {
    return (
      <EmptyState title={t("No application group found")}>
        {t(
          "Namespaces whose names end in -dev, -test, -uat or -preprod become groups. Put others into groups by hand below.",
        )}
      </EmptyState>
    );
  }
  const cell = (value: number | null | undefined, unit: "cores" | "bytes" | "count") =>
    value === null || value === undefined ? t("Unknown") : UNITS[unit].format(value);
  return (
    <Table
      label={t("Application groups")}
      columns={[
        t("Group"),
        t("Environments"),
        t("First seen"),
        t("CPU request, mean"),
        t("CPU request, P95"),
        t("CPU in use, mean"),
        t("Memory request, mean"),
        t("Memory working set, mean"),
        t("Running pods, mean"),
        t("Coverage"),
      ]}
    >
      {view.groups.map((group) => {
        const cpu = group.consumption.cpu_request;
        return (
          <tr key={group.name} className="tabular-nums">
            <RowHeader>{group.name}</RowHeader>
            <td>
              <ul>
                {group.environments.map((item) => (
                  <li key={item.namespace}>
                    {item.namespace}
                    {item.source === "manual" && (
                      <span className="ml-1 text-xs text-muted">{t("by hand")}</span>
                    )}
                  </li>
                ))}
              </ul>
            </td>
            <td className="whitespace-nowrap">
              {group.first_observed ? formatDate(group.first_observed) : t("Unknown")}
            </td>
            <td>{cell(cpu?.mean, "cores")}</td>
            <td>{cell(cpu?.p95, "cores")}</td>
            <td>{cell(group.consumption.cpu_usage?.mean, "cores")}</td>
            <td>{cell(group.consumption.memory_request?.mean, "bytes")}</td>
            <td>{cell(group.consumption.memory_working_set?.mean, "bytes")}</td>
            <td>{cell(group.consumption.pods?.mean, "count")}</td>
            <td>{cpu ? formatCoverage(cpu.coverage) : t("Unknown")}</td>
          </tr>
        );
      })}
    </Table>
  );
}

function MappingForm({ cluster, view }: { cluster: Cluster; view: GroupView }) {
  const mappings = useMappings(cluster.cluster_id, true);
  const save = useSaveMapping();
  const remove = useDeleteMapping();
  const [namespace, setNamespace] = useState("");
  const [group, setGroup] = useState("");
  const [environment, setEnvironment] = useState<Environment>("dev");
  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    save.mutate(
      {
        clusterId: cluster.cluster_id,
        body: {
          namespace: namespace.trim(),
          group_name: group.trim(),
          environment,
        },
      },
      {
        onSuccess: () => {
          setNamespace("");
          setGroup("");
        },
      },
    );
  };
  return (
    <div className="space-y-4 border-t border-line p-5">
      <form onSubmit={submit} className="grid items-end gap-4 sm:grid-cols-4">
        <Field label={t("Namespace")}>
          {(props) => (
            <input
              {...props}
              list="unmatched-namespaces"
              required
              value={namespace}
              onChange={(event) => {
                setNamespace(event.target.value);
              }}
            />
          )}
        </Field>
        <datalist id="unmatched-namespaces">
          {view.unmatched.map((item) => (
            <option key={item} value={item} />
          ))}
        </datalist>
        <Field label={t("Group")}>
          {(props) => (
            <input
              {...props}
              required
              value={group}
              onChange={(event) => {
                setGroup(event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("Environment")}>
          {(props) => (
            <select
              {...props}
              value={environment}
              onChange={(event) => {
                setEnvironment(event.target.value as Environment);
              }}
            >
              {ENVIRONMENTS.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {t("Put into the group")}
        </Button>
      </form>
      <ActionError error={save.error ?? remove.error} />
      {mappings.data && mappings.data.length > 0 && (
        <Table
          label={t("Namespaces put into groups by hand")}
          columns={[t("Namespace"), t("Group"), t("Environment"), t("Changed by"), t("Actions")]}
        >
          {mappings.data.map((item) => (
            <tr key={item.namespace}>
              <RowHeader>{item.namespace}</RowHeader>
              <td>{item.group_name}</td>
              <td>{item.environment}</td>
              <td>{item.changed_by ?? t("Unknown")}</td>
              <td>
                <Button
                  aria-label={t("Return {name} to the suffix rule", {
                    name: item.namespace,
                  })}
                  disabled={remove.isPending}
                  onClick={() => {
                    remove.mutate({
                      clusterId: cluster.cluster_id,
                      namespace: item.namespace,
                    });
                  }}
                >
                  {t("Return to the rule")}
                </Button>
              </td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

function Outside({ cluster, view }: { cluster: Cluster; view: GroupView }) {
  const can = useCan();
  const list = (items: string[]) => (items.length ? items.join(", ") : t("None"));
  return (
    <Panel title={t("Namespaces outside the groups")}>
      <Facts
        items={[
          [t("Without a group"), list(view.unmatched)],
          [t("System namespaces, left out"), list(view.system)],
          [
            t("Conflicts"),
            view.conflicts.length
              ? view.conflicts
                  .map((item) =>
                    t("{group} {environment}: {namespaces}", {
                      group: item.group,
                      environment: item.environment,
                      namespaces: item.namespaces.join(", "),
                    }),
                  )
                  .join("; ")
              : t("None"),
          ],
        ]}
      />
      <p className="px-5 pb-4 text-sm text-muted">
        {t(
          "Order of rules: a mapping by hand, then the suffix rule. The collector of today only sends namespaces that follow the rule, so others appear once the namespace inventory exists (planned).",
        )}
      </p>
      {can("clusters.manage") && <MappingForm cluster={cluster} view={view} />}
    </Panel>
  );
}

function Openings({ view }: { view: GroupView }) {
  return (
    <Panel title={t("First seen in the metrics")}>
      <p className="px-5 pt-4 text-sm text-muted">
        {view.openings_counted_from
          ? t(
              "First running pod after {date}. These are observations, not creation or allocation dates: what existed when collection began is not counted as new, and closings are not known yet.",
              { date: formatTime(view.openings_counted_from) },
            )
          : t("No measurement yet.")}
      </p>
      {view.openings.length === 0 ? (
        <p className="p-5">{t("Nothing new seen since collection began.")}</p>
      ) : (
        <Table
          label={t("First seen in the metrics")}
          columns={[t("Time"), t("Group"), t("Environment"), t("Kind")]}
        >
          {view.openings.map((item) => (
            <tr key={`${item.group}-${item.environment}-${item.at}`}>
              <RowHeader>{formatTime(item.at)}</RowHeader>
              <td>{item.group}</td>
              <td>{item.environment}</td>
              <td>{item.kind === "opened" ? t("New group") : t("New environment")}</td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}

interface ScenarioValues {
  cpu: string;
  memory: string;
  pods: string;
  usageCpu: string;
  usageMemory: string;
  environments: string;
  lead: string;
  threshold: string;
  reserve: string;
  horizon: string;
  cases: Record<CaseName, { open: string; close: string; environments: string }>;
}

const number = (text: string): number | null => {
  const value = Number(text.replace(",", "."));
  return text.trim() === "" || !Number.isFinite(value) ? null : value;
};
const shown = (value: number | null | undefined, digits = 2) =>
  value === null || value === undefined ? "" : String(Number(value.toFixed(digits)));

function initialValues(view: GroupView, cluster: Cluster): ScenarioValues {
  const typical = typicalGroup(view);
  const memory = typical.memory_request ?? null;
  const usage = typical.memory_working_set ?? null;
  return {
    cpu: shown(typical.cpu_request),
    memory: memory === null ? "" : shown(memory / GIB),
    pods: shown(typical.pods, 1),
    usageCpu: shown(typical.cpu_usage),
    usageMemory: usage === null ? "" : shown(usage / GIB),
    environments: shown(view.environments_per_group, 2),
    lead: "30",
    threshold: String(cluster.cpu_warning_pct),
    reserve: "0",
    horizon: "365",
    cases: {
      low: { open: "1", close: "0", environments: "0" },
      base: { open: "2", close: "0", environments: "0" },
      high: { open: "4", close: "0", environments: "0" },
    },
  };
}

function toInput(values: ScenarioValues): ScenarioInput {
  const gib = (text: string) => {
    const value = number(text);
    return value === null ? null : value * GIB;
  };
  return {
    horizon_days: number(values.horizon) ?? 365,
    lead_days: number(values.lead) ?? 0,
    threshold_pct: number(values.threshold) ?? 80,
    reserve_pct: number(values.reserve) ?? 0,
    per_group: {
      cpu_request: number(values.cpu),
      memory_request: gib(values.memory),
      pods: number(values.pods),
      cpu_usage: number(values.usageCpu),
      memory_working_set: gib(values.usageMemory),
    },
    environments_per_group: number(values.environments),
    cases: CASES.map((name) => ({
      name,
      new_groups_per_month: number(values.cases[name].open) ?? 0,
      closed_groups_per_month: number(values.cases[name].close) ?? 0,
      new_environments_per_month: number(values.cases[name].environments) ?? 0,
    })),
  };
}

function NumberField({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label} hint={hint}>
      {(props) => (
        <input
          {...props}
          inputMode="decimal"
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      )}
    </Field>
  );
}

function StoredForecastLine({
  id,
  metric,
  children,
}: {
  id: string;
  metric: string;
  children: (chart: ReturnType<typeof useForecastChart>["data"]) => ReactNode;
}) {
  const chart = useForecastChart(id, metric, 30);
  return <>{children(chart.error ? undefined : chart.data)}</>;
}

function ScenarioChart({ cluster, result }: { cluster: Cluster; result: ScenarioResult }) {
  const [resource, setResource] = useState<GrowthResource>("cpu_request");
  const measured = useHistory({
    clusterIds: [cluster.cluster_id],
    metrics: [DEMAND_METRIC[resource]],
    days: 30,
  });
  const stored = useForecasts(cluster.cluster_id);
  const latest = stored.data?.items[0]?.id;
  const draw = (forecast: Parameters<typeof scenarioChart>[3]) => {
    const chart = scenarioChart(result, resource, measured.data, forecast);
    if (!chart) {
      return (
        <Panel>
          <EmptyState title={t("Nothing to draw")}>
            {t("This resource has no measured capacity or no amount per group.")}
          </EmptyState>
        </Panel>
      );
    }
    return (
      <LinePanel
        title={t("{resource}: measured, stored forecast and scenario", {
          resource: RESOURCE_LABELS[resource],
        })}
        label={t("Daily averages before the newest measurement, the scenario after it.")}
        note={t(
          "Day 0 is the newest measurement ({date}). The scenario band shows assumptions, not a prediction interval; the stored forecast is drawn as it was calculated and is not changed.",
          { date: result.origin ? formatTime(result.origin) : t("Unknown") },
        )}
        timestamps={chart.timestamps}
        lines={chart.lines}
        unit={chart.unit}
      />
    );
  };
  return (
    <div className="space-y-3">
      <div className="w-64">
        <Field label={t("Resource")}>
          {(props) => (
            <select
              {...props}
              value={resource}
              onChange={(event) => {
                setResource(event.target.value as GrowthResource);
              }}
            >
              {Object.entries(RESOURCE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      {latest ? (
        <StoredForecastLine id={latest} metric={DEMAND_METRIC[resource]}>
          {(forecast) => draw(forecast)}
        </StoredForecastLine>
      ) : (
        draw(undefined)
      )}
    </div>
  );
}

function Decision({ result }: { result: ScenarioResult }) {
  const fit = result.fit;
  return (
    <div className="space-y-6">
      <Panel title={t("Decision")}>
        <Facts
          items={[
            [t("Calculated from"), result.origin ? formatTime(result.origin) : t("Unknown")],
            [t("Data"), <SourceLabel key="source" dataset={result.dataset} />],
            [
              t("Whole groups that still fit"),
              fit.groups === null
                ? t("Unknown")
                : `${formatCount(fit.groups)}${fit.conditional ? ` (${t("conditional")})` : ""}`,
            ],
            [
              t("Limited by"),
              fit.limited_by ? RESOURCE_LABELS[fit.limited_by as GrowthResource] : t("Unknown"),
            ],
            ...CASES.filter((name) => name in result.first_bottleneck).map(
              (name) =>
                [
                  t("First bottleneck, {name}", { name: CASE_LABELS[name] }),
                  result.first_bottleneck[name]
                    ? RESOURCE_LABELS[result.first_bottleneck[name] as GrowthResource]
                    : t("None within the horizon"),
                ] as [string, string],
            ),
          ]}
        />
        {result.stale && (
          <p className="px-5 pb-3 text-sm text-bad">
            {t("The newest measurement is old: dates count from it, not from today.")}
          </p>
        )}
        {fit.conditional && (
          <p className="px-5 pb-3 text-sm text-muted">
            {t(
              "Conditional: some resources are not known per group or not measured, and could be tighter.",
            )}
          </p>
        )}
        <p className="px-5 pb-4 text-sm text-muted">
          {t(
            "Planning limit: the earlier of {threshold}% and the reserve of {reserve}%, taken once. Latest request: the day the limit is reached minus {lead}. A month is {days} days.",
            {
              threshold: String(result.threshold_pct),
              reserve: String(result.reserve_pct),
              lead: plural(result.lead_days, "{count} day", "{count} days"),
              days: result.days_per_month.toFixed(2),
            },
          )}
        </p>
      </Panel>
      {result.resources.map((resource) => (
        <Panel key={resource.resource} title={RESOURCE_LABELS[resource.resource]}>
          <Facts
            items={[
              [t("Measured now"), formatAmount(resource.unit, resource.present)],
              [t("Capacity"), formatAmount(resource.unit, resource.capacity)],
              [t("Per group"), formatAmount(resource.unit, resource.per_group)],
              [
                t("Counts for"),
                resource.kind === "usage" ? t("Followed apart; not for planning") : t("Planning"),
              ],
            ]}
          />
          {resource.cases.length === 0 ? (
            <p className="px-5 pb-5 text-sm text-muted">
              {t(
                "Not calculated: the measurement, the capacity or the amount per group is missing.",
              )}
            </p>
          ) : (
            <Table
              label={t("Thresholds of {resource}", {
                resource: RESOURCE_LABELS[resource.resource],
              })}
              columns={[
                t("Scenario"),
                t("Change a day"),
                ...(resource.cases[0]?.crossings.map((item) => `${String(item.pct)}%`) ?? []),
                t("Planning limit"),
                t("Latest request"),
              ]}
            >
              {resource.cases.map((item) => (
                <tr key={item.name}>
                  <RowHeader>{CASE_LABELS[item.name]}</RowHeader>
                  <td className="tabular-nums">
                    {formatAmount(resource.unit, item.change_per_day)}
                  </td>
                  {item.crossings.map((crossing) => (
                    <td key={crossing.pct}>{crossingText(crossing, result.horizon_days)}</td>
                  ))}
                  <td>{crossingText(item.planning, result.horizon_days)}</td>
                  <td className={item.planning.overdue ? "font-medium text-bad" : ""}>
                    {requestText(item.planning)}
                  </td>
                </tr>
              ))}
            </Table>
          )}
          {resource.cases[1] && (
            <Table
              label={t("Horizons of {resource}", {
                resource: RESOURCE_LABELS[resource.resource],
              })}
              columns={[t("Base scenario after"), t("Demand"), t("Share of capacity")]}
            >
              {resource.cases[1].horizons.map((item) => (
                <tr key={item.days} className="tabular-nums">
                  <RowHeader>{plural(item.days, "{count} day", "{count} days")}</RowHeader>
                  <td>{formatAmount(resource.unit, item.demand)}</td>
                  <td>
                    {item.share === null ? t("Unknown") : `${(item.share * 100).toFixed(1)}%`}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Panel>
      ))}
    </div>
  );
}

function Scenario({ cluster, view }: { cluster: Cluster; view: GroupView }) {
  const [values, setValues] = useState(() => initialValues(view, cluster));
  const run = useScenario();
  const set = (changes: Partial<ScenarioValues>) => {
    setValues((previous) => ({ ...previous, ...changes }));
  };
  const setCase = (name: CaseName, key: "open" | "close" | "environments", value: string) => {
    setValues((previous) => ({
      ...previous,
      cases: {
        ...previous.cases,
        [name]: { ...previous.cases[name], [key]: value },
      },
    }));
  };
  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    run.mutate({ clusterId: cluster.cluster_id, body: toInput(values) });
  };
  return (
    <>
      <Panel title={t("Growth scenario")}>
        <form onSubmit={submit} className="space-y-5 p-5">
          <p className="text-sm text-muted">
            {t(
              "A manual scenario next to the stored forecasts, never added to them. The amounts per group start from the measured groups, each weighing the same; change them freely. Usage is followed apart from the requests.",
            )}
          </p>
          <fieldset className="grid gap-4 sm:grid-cols-5">
            <legend className="mb-2 font-medium">{t("One whole group, all environments")}</legend>
            <NumberField
              label={t("CPU request (cores)")}
              value={values.cpu}
              onChange={(cpu) => {
                set({ cpu });
              }}
            />
            <NumberField
              label={t("Memory request (GiB)")}
              value={values.memory}
              onChange={(memory) => {
                set({ memory });
              }}
            />
            <NumberField
              label={t("Running pods")}
              value={values.pods}
              onChange={(pods) => {
                set({ pods });
              }}
            />
            <NumberField
              label={t("CPU in use (cores)")}
              value={values.usageCpu}
              onChange={(usageCpu) => {
                set({ usageCpu });
              }}
            />
            <NumberField
              label={t("Memory working set (GiB)")}
              value={values.usageMemory}
              onChange={(usageMemory) => {
                set({ usageMemory });
              }}
            />
          </fieldset>
          <fieldset>
            <legend className="mb-2 font-medium">{t("Per month")}</legend>
            <Table
              label={t("Scenario cases")}
              columns={[
                t("Scenario"),
                t("New groups"),
                t("Closed groups"),
                t("New environments of existing groups"),
              ]}
            >
              {CASES.map((name) => (
                <tr key={name}>
                  <RowHeader>{CASE_LABELS[name]}</RowHeader>
                  {(["open", "close", "environments"] as const).map((key) => (
                    <td key={key}>
                      <input
                        aria-label={t("{field}, {name}", {
                          field:
                            key === "open"
                              ? t("New groups")
                              : key === "close"
                                ? t("Closed groups")
                                : t("New environments of existing groups"),
                          name: CASE_LABELS[name],
                        })}
                        inputMode="decimal"
                        className="w-24 rounded border border-line bg-surface px-2 py-1"
                        value={values.cases[name][key]}
                        onChange={(event) => {
                          setCase(name, key, event.target.value);
                        }}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </Table>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-5">
            <NumberField
              label={t("Environments per group")}
              value={values.environments}
              onChange={(environments) => {
                set({ environments });
              }}
            />
            <NumberField
              label={t("Planning threshold (%)")}
              value={values.threshold}
              onChange={(threshold) => {
                set({ threshold });
              }}
            />
            <NumberField
              label={t("Safety reserve (%)")}
              value={values.reserve}
              onChange={(reserve) => {
                set({ reserve });
              }}
            />
            <NumberField
              label={t("Days to get capacity")}
              value={values.lead}
              onChange={(lead) => {
                set({ lead });
              }}
            />
            <NumberField
              label={t("Horizon (days)")}
              value={values.horizon}
              onChange={(horizon) => {
                set({ horizon });
              }}
            />
          </div>
          <div className="flex items-center gap-4">
            <Button type="submit" variant="primary" disabled={run.isPending}>
              {t("Calculate the scenario")}
            </Button>
            <ActionError error={run.error} />
          </div>
        </form>
      </Panel>
      {run.data && (
        <>
          <ScenarioChart cluster={cluster} result={run.data} />
          <Decision result={run.data} />
        </>
      )}
    </>
  );
}

function Growth({ cluster, picker }: { cluster: Cluster; picker: ReactNode }) {
  const can = useCan();
  const [days, setDays] = useState(30);
  const [environment, setEnvironment] = useState("");
  const query = useGroups(cluster.cluster_id, days, environment);
  const exportUrl = api.groupsExportUrl(cluster.cluster_id, days);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        {picker}
        <div className="w-40">
          <Field label={t("Period")}>
            {(props) => (
              <select
                {...props}
                value={days}
                onChange={(event) => {
                  setDays(Number(event.target.value));
                }}
              >
                {PERIODS.map((item) => (
                  <option key={item} value={item}>
                    {plural(item, "Last {count} day", "Last {count} days")}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        <div className="w-40">
          <Field label={t("Environment")}>
            {(props) => (
              <select
                {...props}
                value={environment}
                onChange={(event) => {
                  setEnvironment(event.target.value);
                }}
              >
                <option value="">{t("All environments")}</option>
                {ENVIRONMENTS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        <a href={exportUrl} className={buttonClass()}>
          {t("Download CSV")}
        </a>
      </div>
      <QueryView
        query={query}
        label={t(
          "Calculating application groups. A long period of a large cluster takes up to half a minute.",
        )}
      >
        {(view) => (
          <>
            <Panel title={t("Application groups")}>
              <Facts
                items={[
                  [t("Data"), <SourceLabel key="source" dataset={view.dataset} />],
                  [t("Groups"), formatCount(view.groups.length)],
                  [
                    t("Applications in the active-active group"),
                    view.business
                      ? t("{count} in {clusters}", {
                          count: formatCount(view.business.groups),
                          clusters: view.business.clusters.join(", "),
                        })
                      : t("Not paired"),
                  ],
                  [
                    t("Environments per group"),
                    view.environments_per_group === null
                      ? t("Unknown")
                      : view.environments_per_group.toFixed(2),
                  ],
                  [
                    t("Period"),
                    view.period_start && view.period_end
                      ? `${formatTime(view.period_start)} – ${formatTime(view.period_end)}`
                      : t("No data"),
                  ],
                ]}
              />
              {view.pending_before && (
                <p role="status" className="px-5 pb-3 text-sm font-medium">
                  {t(
                    "OPIP is still summarising older measurements, newest first. Until it is done the period starts at {time}, and namespaces may have existed earlier than shown.",
                    { time: formatTime(view.pending_before) },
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
              <p className="px-5 pb-4 text-sm text-muted">
                {t(
                  "Source: stored workload metrics. At every measurement the environments of a group are added up (value per replica × running replicas), then averaged per hour; statistics come afterwards, so peaks at different hours are never added. Requests use the largest request of a container times its replicas: approximate when replicas differ. Missing measurements lower the coverage and are never zero.",
                )}
              </p>
              <GroupTable view={view} />
            </Panel>
            {can("forecasts.view") && <NamespaceCapacity cluster={cluster} days={days} />}
            <Outside cluster={cluster} view={view} />
            <Openings view={view} />
            {can("forecasts.view") && (
              <Scenario
                key={`${cluster.cluster_id}-${String(days)}`}
                cluster={cluster}
                view={view}
              />
            )}
          </>
        )}
      </QueryView>
    </div>
  );
}

export function GrowthPage() {
  return (
    <Page
      title={t("Application growth")}
      description={t(
        "Application groups, what they use, and a manual growth scenario next to the time series forecast while history is short.",
      )}
      actions={<Tabs />}
    >
      <WithCluster purpose={t("Groups are found in stored workload metrics.")}>
        {(cluster, picker) => <Growth cluster={cluster} picker={picker} />}
      </WithCluster>
    </Page>
  );
}
