import { type Cluster, type ClusterInput, ENVIRONMENTS, SOURCE_TYPES } from "../types/api";
import { z } from "./zod";
import { t } from "../i18n";

export const SLUG = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
export const SLUG_MESSAGE = t(
  "Use 1 to 63 lowercase letters, digits and hyphens, starting and ending with a letter or digit",
);

const percent = z.number(t("Enter a number")).int(t("Enter a whole number")).min(1).max(100);
const positiveOrEmpty = z.number(t("Enter a number")).positive().nullable();

/** Quick feedback in the form. The backend validates everything again. */
export const clusterSchema = z
  .object({
    cluster_id: z.string().regex(SLUG, SLUG_MESSAGE),
    display_name: z.string().trim().min(1, t("Enter a name")).max(200),
    description: z.string().max(2000),
    environment: z.enum(ENVIRONMENTS),
    network_zone: z.string().max(63),
    openshift_version: z.string().regex(/^(\d+\.\d+(\.\d+)?)?$/, t("Use a version such as 4.20")),
    group_name: z.string().max(63),
    timezone: z.string().min(1, t("Enter a time zone")),
    enabled: z.boolean(),
    source_type: z.enum(SOURCE_TYPES),
    folder_path: z.string().max(1000),
    auto_import: z.boolean(),
    import_interval_minutes: z.number(t("Enter a number")).int().min(1).max(10_080),
    cpu_warning_pct: percent,
    memory_warning_pct: percent,
    pod_warning_pct: percent,
    headroom_pct: z.number(t("Enter a number")).int().min(0).max(90),
    min_coverage_pct: percent,
    worker_model: z.string().max(63),
    cpu_cores_per_node: positiveOrEmpty,
    memory_gib_per_node: positiveOrEmpty,
  })
  .refine((values) => values.source_type === "synthetic" || values.folder_path.trim() !== "", {
    path: ["folder_path"],
    error: t("Choose the folder that holds this cluster's files"),
  });

export type ClusterForm = z.infer<typeof clusterSchema>;

export const NEW_CLUSTER: ClusterForm = {
  cluster_id: "",
  display_name: "",
  description: "",
  environment: "NONPROD",
  network_zone: "",
  openshift_version: "",
  group_name: "",
  timezone: "UTC",
  enabled: true,
  source_type: "local_folder",
  folder_path: "",
  auto_import: false,
  import_interval_minutes: 15,
  cpu_warning_pct: 80,
  memory_warning_pct: 80,
  pod_warning_pct: 80,
  headroom_pct: 20,
  min_coverage_pct: 90,
  worker_model: "",
  cpu_cores_per_node: null,
  memory_gib_per_node: null,
};

export function toForm(cluster: Cluster): ClusterForm {
  return {
    cluster_id: cluster.cluster_id,
    display_name: cluster.display_name,
    description: cluster.description ?? "",
    environment: cluster.environment,
    network_zone: cluster.network_zone ?? "",
    openshift_version: cluster.openshift_version ?? "",
    group_name: cluster.group?.name ?? "",
    timezone: cluster.timezone,
    enabled: cluster.enabled,
    source_type: cluster.source_type,
    folder_path: cluster.folder_path ?? "",
    auto_import: cluster.auto_import,
    import_interval_minutes: cluster.import_interval_minutes,
    cpu_warning_pct: cluster.cpu_warning_pct,
    memory_warning_pct: cluster.memory_warning_pct,
    pod_warning_pct: cluster.pod_warning_pct,
    headroom_pct: cluster.headroom_pct,
    min_coverage_pct: cluster.min_coverage_pct,
    worker_model: cluster.hardware?.worker_model ?? "",
    cpu_cores_per_node: cluster.hardware?.cpu_cores_per_node ?? null,
    memory_gib_per_node: cluster.hardware?.memory_gib_per_node ?? null,
  };
}

/** The request body. An existing cluster keeps its identifier, so it is not sent then. */
export function toInput(form: ClusterForm, isNew: boolean): ClusterInput & { cluster_id?: string } {
  const {
    cluster_id,
    worker_model,
    cpu_cores_per_node,
    memory_gib_per_node,
    folder_path,
    auto_import,
    ...rest
  } = form;
  const synthetic = form.source_type === "synthetic";
  const described =
    worker_model !== "" || cpu_cores_per_node !== null || memory_gib_per_node !== null;
  return {
    ...(isNew ? { cluster_id } : {}),
    ...rest,
    folder_path: synthetic ? null : folder_path,
    auto_import: !synthetic && auto_import,
    hardware: described
      ? { worker_model: worker_model || null, cpu_cores_per_node, memory_gib_per_node }
      : null,
  };
}
