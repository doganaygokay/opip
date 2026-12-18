import type { SyntheticCluster, SyntheticParams } from "../types/api";
import { SLUG, SLUG_MESSAGE } from "./clusterForm";
import { z } from "./zod";
import { t } from "../i18n";

const amount = (min: number, max: number) =>
  z
    .number(t("Enter a number"))
    .min(min, t("At least {min}", { min: String(min) }))
    .max(max, t("At most {max}", { max: String(max) }));
const whole = (min: number, max: number) => amount(min, max).int(t("Enter a whole number"));
const positive = z.number(t("Enter a number")).positive(t("Must be greater than 0"));
const growth = z.number(t("Enter a number"));

/** Quick feedback in the form. The backend validates everything again, across fields too. */
export const syntheticSchema = z.object({
  name: z.string().trim().min(1, t("Enter a name")).max(200),
  scenario: z.string(),
  seed: whole(0, 2 ** 32 - 1),
  days: whole(14, 365),
  // Value of a datetime-local input, read as UTC. Empty: the last full hour.
  end_at: z.string(),
  resolution_minutes: z.number(),
  workload_resolution_minutes: z.number(),
  timezone: z.string().min(1, t("Enter a time zone")),
  deployments: whole(0, 500),
  containers_per_deployment: whole(1, 3),
  daily_seasonality: amount(0, 1),
  weekly_seasonality: amount(0, 1),
  noise: amount(0, 0.5),
  over_allocation_pct: amount(0, 1000),
  under_provisioned_pct: amount(0, 100),
  peaks_per_month: amount(0, 60),
  events_per_month: amount(0, 60),
  missing_pct: amount(0, 50),
  duplicate_pct: amount(0, 20),
  invalid_pct: amount(0, 20),
  clusters: z
    .array(
      z.object({
        cluster_id: z.string().regex(SLUG, SLUG_MESSAGE),
        worker_nodes: whole(2, 200),
        cpu_per_node: positive,
        memory_gib_per_node: positive,
        max_pods_per_node: whole(10, 1000),
        cpu_request: positive,
        memory_request_gib: positive,
        pods: whole(10, 100_000),
        namespaces: whole(1, 10_000),
        cpu_growth_per_day: growth,
        memory_growth_gib_per_day: growth,
        pod_growth_per_day: growth,
        traffic_weight: positive,
      }),
    )
    .min(1)
    .max(10),
});

export type SyntheticForm = z.infer<typeof syntheticSchema>;
type NumberField<T> = { [K in keyof T]: T[K] extends number ? K : never }[keyof T];

export const CLUSTER_FIELDS: [NumberField<SyntheticCluster>, string][] = [
  ["worker_nodes", t("Worker nodes")],
  ["cpu_per_node", t("CPU per node (cores)")],
  ["memory_gib_per_node", t("Memory per node (GiB)")],
  ["max_pods_per_node", t("Pod limit per node")],
  ["cpu_request", t("CPU request at start (cores)")],
  ["memory_request_gib", t("Memory request at start (GiB)")],
  ["pods", t("Pods at start")],
  ["namespaces", t("Namespaces")],
  ["cpu_growth_per_day", t("CPU growth per day (cores)")],
  ["memory_growth_gib_per_day", t("Memory growth per day (GiB)")],
  ["pod_growth_per_day", t("Pod growth per day")],
  ["traffic_weight", t("Traffic weight")],
];

export const BEHAVIOR_FIELDS: [NumberField<SyntheticParams>, string, string][] = [
  ["daily_seasonality", t("Daily cycle (0 to 1)"), t("Difference between day and night.")],
  [
    "weekly_seasonality",
    t("Weekly cycle (0 to 1)"),
    t("Difference between weekdays and weekends."),
  ],
  ["noise", t("Random variation (0 to 0.5)"), t("Hour-to-hour fluctuation.")],
  ["peaks_per_month", t("Short peaks per month"), t("Demand that goes away again.")],
  [
    "events_per_month",
    t("Business events per month"),
    t("Campaigns, migrations and node changes."),
  ],
  ["over_allocation_pct", t("Over-allocation (%)"), t("How far requests exceed usage.")],
  ["under_provisioned_pct", t("Under-provisioned workloads (%)"), t("Use more than they request.")],
  ["deployments", t("Detailed workloads per cluster"), t("Stored with container metrics.")],
  ["containers_per_deployment", t("Containers per workload"), t("1 to 3.")],
  ["missing_pct", t("Missing records (%)"), t("Left out, never written as zero.")],
  ["duplicate_pct", t("Duplicate records (%)"), t("Delivered twice.")],
  ["invalid_pct", t("Invalid records (%)"), t("Must be refused by the import.")],
];

export const NEW_CLUSTER_VALUES: SyntheticCluster = {
  cluster_id: "",
  worker_nodes: 8,
  cpu_per_node: 60,
  memory_gib_per_node: 240,
  max_pods_per_node: 250,
  cpu_request: 280,
  memory_request_gib: 950,
  pods: 1500,
  namespaces: 180,
  cpu_growth_per_day: 1.2,
  memory_growth_gib_per_day: 4,
  pod_growth_per_day: 5,
  traffic_weight: 1,
};

/** Share of capacity, in percent, that growth alone leads to at the end of the history. */
export function finalShares(cluster: SyntheticCluster, days: number) {
  const share = (start: number, growth: number, perNode: number) =>
    ((start + growth * days) / (perNode * cluster.worker_nodes)) * 100;
  return {
    cpu: share(cluster.cpu_request, cluster.cpu_growth_per_day, cluster.cpu_per_node),
    memory: share(
      cluster.memory_request_gib,
      cluster.memory_growth_gib_per_day,
      cluster.memory_gib_per_node,
    ),
    pods: share(cluster.pods, cluster.pod_growth_per_day, cluster.max_pods_per_node),
  };
}

/** An identifier such as nonprod-03 that is not used yet. */
export function nextClusterId(used: string[]): string {
  let index = used.length + 1;
  const name = () => `nonprod-${String(index).padStart(2, "0")}`;
  while (used.includes(name())) index++;
  return name();
}

export function toSyntheticForm(params: SyntheticParams): SyntheticForm {
  return { ...params, end_at: params.end_at?.slice(0, 16) ?? "" };
}

export function toSyntheticParams(form: SyntheticForm): SyntheticParams {
  return { ...form, end_at: form.end_at ? `${form.end_at.slice(0, 16)}:00Z` : null };
}
