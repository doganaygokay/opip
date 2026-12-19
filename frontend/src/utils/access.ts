import type { Permission, Role, RoleInput } from "../types/api";
import { t } from "../i18n";

export const AREA_LABELS: Record<string, string> = {
  capacity: t("Capacity"),
  forecasts: t("Capacity forecast"),
  models: t("Model performance"),
  optimization: t("Resource optimization"),
  events: t("Business events"),
  data: t("Data and clusters"),
  synthetic: t("Synthetic data"),
  access: t("Access control"),
};

export const PERMISSION_LABELS: Record<
  Permission,
  { label: string; hint: string }
> = {
  "capacity.view": {
    label: t("View capacity"),
    hint: t(
      "Overview, clusters, nodes, comparison and history of cluster totals.",
    ),
  },
  "forecasts.view": {
    label: t("View forecasts"),
    hint: t("Stored forecasts and their charts."),
  },
  "forecasts.run": {
    label: t("Calculate forecasts"),
    hint: t("Start and delete forecasts."),
  },
  "models.view": {
    label: t("View model tests"),
    hint: t("How well each model predicted."),
  },
  "models.run": {
    label: t("Test models"),
    hint: t("Start and delete model tests."),
  },
  "optimization.view": {
    label: t("View recommendations"),
    hint: t(
      "Recommended requests of containers. The only permission a namespace role can have.",
    ),
  },
  "optimization.run": {
    label: t("Analyse workloads"),
    hint: t("Start and delete the analysis of a cluster."),
  },
  "events.view": {
    label: t("View events"),
    hint: t("Business events and unusual days."),
  },
  "events.edit": {
    label: t("Edit events"),
    hint: t("Register, change and delete events."),
  },
  "data.view": {
    label: t("View imports"),
    hint: t("Import history, jobs and data quality."),
  },
  "data.import": {
    label: t("Import data"),
    hint: t("Import collected files."),
  },
  "clusters.manage": {
    label: t("Manage clusters"),
    hint: t("Add, change and delete clusters and their data folders."),
  },
  "synthetic.manage": {
    label: t("Manage synthetic data"),
    hint: t("Generate and delete synthetic datasets."),
  },
  "access.manage": {
    label: t("Manage access"),
    hint: t(
      "Roles, groups, users and the audit log. Gives control over everything.",
    ),
  },
};

export const AUDIT_LABELS: Record<string, string> = {
  login: t("Signed in"),
  login_failed: t("Wrong password"),
  login_locked: t("Locked after failed attempts"),
  logout: t("Signed out"),
  role_created: t("Role created"),
  role_saved: t("Role changed"),
  role_deleted: t("Role deleted"),
  sessions_ended: t("Signed out by an administrator"),
};

/** One entry per line, blanks and repeats left out. */
export function lines(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[\n,]/)
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  ];
}

export interface RoleForm {
  name: string;
  description: string;
  permissions: Permission[];
  allClusters: boolean;
  clusters: string[];
  namespaces: string;
  groups: string;
}

export const NEW_ROLE: RoleForm = {
  name: "",
  description: "",
  permissions: [],
  allClusters: true,
  clusters: [],
  namespaces: "",
  groups: "",
};

export function roleForm(role: Role): RoleForm {
  return {
    name: role.name,
    description: role.description ?? "",
    permissions: role.permissions,
    allClusters: role.clusters.length === 0,
    clusters: role.clusters,
    namespaces: role.namespaces.join("\n"),
    groups: role.groups.join("\n"),
  };
}

export function roleInput(form: RoleForm): RoleInput {
  return {
    name: form.name.trim(),
    description: form.description.trim() || null,
    permissions: form.permissions,
    clusters: form.allClusters ? [] : form.clusters,
    namespaces: lines(form.namespaces.toLowerCase()),
    groups: lines(form.groups),
  };
}

/** Plain words for what a role covers. */
export function scopeText(
  clusters: string[] | null,
  namespaces: string[] | null,
): string {
  const where =
    clusters === null || clusters.length === 0
      ? t("All clusters")
      : t("Clusters: {list}", { list: clusters.join(", ") });
  const which =
    namespaces === null || namespaces.length === 0
      ? t("all namespaces")
      : t("namespaces {list}", { list: namespaces.join(", ") });
  return `${where}; ${which}`;
}
