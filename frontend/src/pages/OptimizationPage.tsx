import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AnalysisForm } from "../components/AnalysisForm";
import { NamespacePanel, SummaryPanels } from "../components/OptimizationSummary";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { RecommendationDetail } from "../components/RecommendationDetail";
import { RecommendationTable } from "../components/RecommendationTable";
import { Button, buttonClass, Field } from "../components/ui";
import { useClusters } from "../hooks/useClusters";
import { useOptimizationSummary } from "../hooks/useOptimization";
import { t } from "../i18n";
import { type Cluster, ENVIRONMENTS, type OptimizationSummary } from "../types/api";
import { formatCount } from "../utils/format";
import { parseNumber } from "../utils/forms";
import {
  ALL_OF,
  DECISIONS,
  type FilterName,
  filtersFrom,
  hasFilters,
  RESOURCE_NAMES,
  RESOURCES,
  RISKS,
} from "../utils/optimization";

const SORTS = {
  cpu_gain: t("Most CPU to free"),
  memory_gain: t("Most memory to free"),
  cpu_shortage: t("Most CPU missing"),
  memory_shortage: t("Most memory missing"),
  name: t("Name"),
};
type Change = (values: Record<string, string>) => void;

interface ChoiceProps {
  label: string;
  value: string;
  options: [string, string][];
  /** Text of the choice that means no filter. */
  all?: string;
  onChange: (value: string) => void;
}

function Choice({ label, value, options, all, onChange }: ChoiceProps) {
  return (
    <Field label={label}>
      {(props) => (
        <select
          {...props}
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        >
          {all && <option value="">{all}</option>}
          {options.map(([id, text]) => (
            <option key={id} value={id}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

interface TypedProps {
  label: string;
  hint?: string;
  value: string;
  disabled?: boolean;
  numeric?: boolean;
  onChange: (value: string) => void;
}

/** Applied with Enter or when leaving the field, not with every key. */
function Typed({ label, hint, value, disabled, numeric = false, onChange }: TypedProps) {
  const [text, setText] = useState(value);
  const number = parseNumber(text);
  const wrong = numeric && text.trim() !== "" && !(Number.isFinite(number) && number >= 0);
  const apply = () => {
    if (wrong) return;
    const next = numeric && text.trim() ? String(number) : text.trim();
    if (next !== value) onChange(next);
  };
  return (
    <Field label={label} hint={hint} error={wrong ? t("Enter a number") : undefined}>
      {(props) => (
        <input
          {...props}
          value={text}
          disabled={disabled}
          inputMode={numeric ? "decimal" : undefined}
          onChange={(event) => {
            setText(event.target.value);
          }}
          onBlur={apply}
          onKeyDown={(event) => {
            if (event.key === "Enter") apply();
          }}
        />
      )}
    </Field>
  );
}

function FilterPanel({ search, change }: { search: URLSearchParams; change: Change }) {
  const value = (name: FilterName) => search.get(name) ?? "";
  const set = (name: FilterName) => (next: string) => {
    // A lowest gain has the unit of the resource, so it goes away with it.
    change(name === "resource" ? { resource: next, min_gain: "" } : { [name]: next });
  };
  const typed = (name: FilterName) => ({
    key: `${name} ${value(name)} ${name === "min_gain" ? value("resource") : ""}`,
    value: value(name),
    onChange: set(name),
  });
  const choice = (name: FilterName) => ({ value: value(name), onChange: set(name) });
  const resource = value("resource");
  const { key: searchKey, ...searchProps } = typed("search");
  const { key: namespaceKey, ...namespaceProps } = typed("namespace");
  const { key: gainKey, ...gainProps } = typed("min_gain");
  const { key: coverageKey, ...coverageProps } = typed("min_coverage_pct");
  return (
    <Panel title={t("Filters")}>
      <div className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-4">
        <Typed
          key={searchKey}
          label={t("Workload")}
          hint={t("Part of a workload, container or namespace name.")}
          {...searchProps}
        />
        <Typed
          key={namespaceKey}
          label={t("Namespace")}
          hint={t("The exact name.")}
          {...namespaceProps}
        />
        <Choice
          label={t("Environment")}
          all={t("All")}
          options={ENVIRONMENTS.map((name) => [name, name])}
          {...choice("environment")}
        />
        <Choice
          label={t("Show")}
          all={t("All containers")}
          options={[
            ["throttled", t("Slowed down by a CPU limit")],
            ["oom", t("At risk of being killed")],
            ["no_recommendation", DECISIONS.none],
          ]}
          {...choice("issue")}
        />
        <Choice
          label={t("Resource")}
          all={t("CPU or memory")}
          options={RESOURCE_NAMES.map((name) => [name, RESOURCES[name].label])}
          {...choice("resource")}
        />
        <Choice
          label={t("Recommendation")}
          all={t("All")}
          options={Object.entries(DECISIONS)}
          {...choice("decision")}
        />
        <Choice
          label={t("Risk")}
          all={t("All")}
          options={Object.entries(RISKS)}
          {...choice("risk")}
        />
        <Typed
          key={gainKey}
          label={t("Lowest gain")}
          hint={
            resource === "cpu"
              ? t("In cores, for all replicas.")
              : resource === "memory"
                ? t("In GiB, for all replicas.")
                : t("Choose CPU or memory first.")
          }
          numeric
          disabled={!resource}
          {...gainProps}
        />
        <Typed key={coverageKey} label={t("Lowest data coverage (%)")} numeric {...coverageProps} />
        <Choice
          label={t("Order")}
          options={Object.entries(SORTS)}
          value={value("sort") || "cpu_gain"}
          onChange={set("sort")}
        />
      </div>
      {hasFilters(search) && (
        <div className="px-5 pb-5">
          <Button
            onClick={() => {
              change({
                environment: "",
                namespace: "",
                search: "",
                resource: "",
                decision: "",
                risk: "",
                min_gain: "",
                min_coverage_pct: "",
                issue: "",
              });
            }}
          >
            {t("Clear filters")}
          </Button>
        </div>
      )}
    </Panel>
  );
}

/** Counts that lead to the containers behind them. */
function Attention({ summary, change }: { summary: OptimizationSummary; change: Change }) {
  const more = (name: "cpu" | "memory") => summary[name].by_decision.increase;
  const items: { label: string; count: number; filter: Record<string, string> }[] = [
    {
      label: t("Request too little CPU"),
      count: more("cpu"),
      filter: { resource: "cpu", decision: "increase", sort: "cpu_shortage" },
    },
    {
      label: t("Request too little memory"),
      count: more("memory"),
      filter: { resource: "memory", decision: "increase", sort: "memory_shortage" },
    },
    {
      label: t("Slowed down by a CPU limit"),
      count: summary.throttled,
      filter: { issue: "throttled" },
    },
    { label: t("At risk of being killed"), count: summary.oom_risk, filter: { issue: "oom" } },
    {
      label: t("Without a recommendation"),
      count: summary.no_recommendation,
      filter: { issue: "no_recommendation" },
    },
  ];
  return (
    <section aria-label={t("Needs attention")}>
      <h2 className="mb-3 text-lg font-semibold">{t("Needs attention")}</h2>
      <ul className="grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-2 lg:grid-cols-5">
        {items.map(({ label, count, filter }) => (
          <li key={label} className="bg-surface">
            <button
              type="button"
              className="flex h-full w-full flex-col items-start px-5 py-4 text-left enabled:hover:bg-canvas"
              disabled={count === 0}
              onClick={() => {
                change({
                  issue: "",
                  resource: "",
                  decision: "",
                  risk: "",
                  min_gain: "",
                  ...filter,
                });
              }}
            >
              <span className="block text-2xl font-semibold tabular-nums">
                {formatCount(count)}
              </span>{" "}
              <span className="text-sm text-muted">{label}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

interface ResultsProps {
  scope: string;
  search: URLSearchParams;
  change: Change;
}

function Results({ scope, search, change }: ResultsProps) {
  const filters = filtersFrom(search, scope);
  const { sort, ...totalsOf } = filters;
  const query = useOptimizationSummary(totalsOf);
  const offset = Math.max(0, Math.floor(Number(search.get("offset")) || 0));
  return (
    <QueryView query={query} label={t("Loading recommendations")}>
      {(summary) =>
        summary.runs.length === 0 && !search.get("environment") ? (
          <Panel>
            <EmptyState title={t("No analysis yet")}>
              {t(
                "Start one above. It compares the requests of every container with what it used, and takes a few seconds to a minute.",
              )}
            </EmptyState>
          </Panel>
        ) : (
          <div
            className={`space-y-6 transition-opacity ${query.isPlaceholderData ? "opacity-50" : ""}`}
          >
            <SummaryPanels summary={summary} />
            <Attention summary={summary} change={change} />
            <NamespacePanel
              summary={summary}
              onSelect={(namespace) => {
                change({ namespace });
              }}
            />
            <FilterPanel search={search} change={change} />
            <RecommendationTable
              filters={{ ...totalsOf, sort }}
              filtered={hasFilters(search)}
              severalClusters={summary.runs.length > 1}
              offset={offset}
              onOffset={(next) => {
                change({ offset: next ? String(next) : "" });
              }}
              onSelect={(id) => {
                change({ id: String(id), offset: offset ? String(offset) : "" });
                window.scrollTo({ top: 0 });
              }}
            />
          </div>
        )
      }
    </QueryView>
  );
}

function Optimizing({ clusters, first }: { clusters: Cluster[]; first: Cluster }) {
  const [search, setSearch] = useSearchParams();
  const kinds = new Set(clusters.map(({ active_dataset }) => active_dataset?.kind));
  const scopes: [string, string][] = [
    ...clusters.map(({ cluster_id, display_name }): [string, string] => [cluster_id, display_name]),
  ];
  // Real and synthetic clusters are never added up.
  if (kinds.has("real")) scopes.push([ALL_OF.real, t("All real clusters")]);
  if (kinds.has("synthetic")) scopes.push([ALL_OF.synthetic, t("All synthetic clusters")]);
  const wanted = search.get("cluster");
  const scope = scopes.find(([id]) => id === wanted)?.[0] ?? first.cluster_id;
  const cluster = clusters.find(({ cluster_id }) => cluster_id === scope) ?? first;
  const id = Number(search.get("id"));

  const change: Change = (values) => {
    setSearch((previous) => {
      const next = new URLSearchParams(previous);
      next.delete("offset"); // other filters start at the first page again
      for (const [name, value] of Object.entries(values)) {
        if (value) next.set(name, value);
        else next.delete(name);
      }
      return next;
    });
  };

  if (id > 0) {
    return (
      <RecommendationDetail
        id={id}
        onBack={() => {
          change({ id: "", offset: search.get("offset") ?? "" });
        }}
      />
    );
  }
  return (
    <div className="space-y-6">
      <Panel title={t("New analysis")}>
        <AnalysisForm
          key={cluster.cluster_id}
          clusters={clusters}
          initial={cluster}
          onStart={(started) => {
            if (started !== scope) change({ cluster: started });
          }}
        />
      </Panel>
      <div className="max-w-xs">
        <Choice
          label={t("Show recommendations of")}
          value={scope}
          options={scopes}
          onChange={(next) => {
            setSearch({ cluster: next });
          }}
        />
      </div>
      <Results scope={scope} search={search} change={change} />
    </div>
  );
}

export function OptimizationPage() {
  const query = useClusters();
  return (
    <Page
      title={t("Resource optimization")}
      description={t(
        "What containers request, compared with what they use, and what they should request instead. OPIP only recommends; it never changes a cluster.",
      )}
    >
      <QueryView query={query} label={t("Loading clusters")}>
        {({ items }) => {
          const withData = items.filter(({ active_dataset }) => active_dataset);
          const [first] = withData;
          if (first) return <Optimizing clusters={withData} first={first} />;
          return (
            <Panel>
              <EmptyState title={t("No cluster has data yet")}>
                {t(
                  "Recommendations come from stored history. Generate synthetic data or import collected files first.",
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
