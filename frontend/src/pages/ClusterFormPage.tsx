import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { type FieldPath, useForm, useWatch } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router";
import { FolderPicker } from "../components/FolderPicker";
import { Page, Panel } from "../components/Page";
import { QueryView } from "../components/QueryState";
import { SourceCheckResult } from "../components/SourceCheckResult";
import { ActionError, Button, buttonClass, Field } from "../components/ui";
import { useCluster, useSaveCluster, useTestSource } from "../hooks/useClusters";
import { type Cluster, ENVIRONMENTS } from "../types/api";
import {
  type ClusterForm,
  clusterSchema,
  NEW_CLUSTER,
  toForm,
  toInput,
} from "../utils/clusterForm";
import { emptyAsNull, TIMEZONES } from "../utils/forms";
import { t } from "../i18n";

const SOURCE_LABELS = {
  synthetic: t("Synthetic data generator"),
  local_folder: t("Folder on this computer"),
  shared_folder: t("Shared folder, mounted on this computer"),
};
const grid = "grid gap-5 p-5 sm:grid-cols-2 lg:grid-cols-3";

function TestSource({ clusterId, disabled }: { clusterId: string; disabled: boolean }) {
  const test = useTestSource();
  return (
    <div className="space-y-3 border-t border-line p-5">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          disabled={disabled || test.isPending}
          onClick={() => {
            test.mutate(clusterId);
          }}
        >
          {t("Test data source")}
        </Button>
        {disabled && <span className="text-sm text-muted">{t("Save your changes first.")}</span>}
      </div>
      {!disabled && test.data && <SourceCheckResult check={test.data} />}
      <ActionError error={test.error} />
    </div>
  );
}

function ClusterEditor({ cluster }: { cluster: Cluster | null }) {
  const navigate = useNavigate();
  const save = useSaveCluster();
  const [browsing, setBrowsing] = useState(false);
  const { register, handleSubmit, control, setValue, formState } = useForm<ClusterForm>({
    resolver: zodResolver(clusterSchema),
    defaultValues: cluster ? toForm(cluster) : NEW_CLUSTER,
  });
  const { errors, isDirty } = formState;
  const [sourceType, autoImport] = useWatch({ control, name: ["source_type", "auto_import"] });
  const readsFolder = sourceType !== "synthetic";

  const number = (name: FieldPath<ClusterForm>, label: string, hint?: string) => (
    <Field label={label} hint={hint} error={errors[name]?.message}>
      {(props) => <input type="number" {...props} {...register(name, { valueAsNumber: true })} />}
    </Field>
  );
  const text = (name: FieldPath<ClusterForm>, label: string, hint?: string) => (
    <Field label={label} hint={hint} error={errors[name]?.message}>
      {(props) => <input {...props} {...register(name)} />}
    </Field>
  );

  const submit = handleSubmit((form) => {
    save.mutate(
      { id: cluster?.cluster_id ?? null, input: toInput(form, cluster === null) },
      { onSuccess: () => void navigate("/settings/clusters") },
    );
  });

  return (
    <form noValidate onSubmit={(event) => void submit(event)} className="space-y-6">
      <Panel title={t("Cluster")}>
        <div className={grid}>
          {text("display_name", t("Name"))}
          <Field
            label={t("Identifier")}
            hint={
              cluster ? t("Cannot be changed.") : t("Must match cluster_id in the metric files.")
            }
            error={errors.cluster_id?.message}
          >
            {(props) => (
              <input {...props} readOnly={cluster !== null} {...register("cluster_id")} />
            )}
          </Field>
          <Field label={t("Environment")} error={errors.environment?.message}>
            {(props) => (
              <select {...props} {...register("environment")}>
                {ENVIRONMENTS.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            )}
          </Field>
          {text("network_zone", t("Network zone"), t("Optional, such as DMZ."))}
          {text("openshift_version", t("OpenShift version"), t("Optional, such as 4.20."))}
          {text(
            "group_name",
            t("Active-active group"),
            t("Clusters with the same name are a group."),
          )}
          <Field label={t("Time zone")} error={errors.timezone?.message}>
            {(props) => <input {...props} list="timezones" {...register("timezone")} />}
          </Field>
          <div className="sm:col-span-2">
            {text("description", t("Description"), t("Optional."))}
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-observed" {...register("enabled")} />
            {t("Enabled")}
          </label>
        </div>
        <datalist id="timezones">
          {TIMEZONES.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </Panel>
      <Panel title={t("Data source")}>
        <div className="space-y-5 p-5">
          <div className="max-w-md">
            <Field label={t("Type")} error={errors.source_type?.message}>
              {(props) => (
                <select {...props} {...register("source_type")}>
                  {Object.entries(SOURCE_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          {readsFolder && (
            <>
              <div className="flex max-w-2xl items-start gap-3">
                <div className="flex-1">
                  <Field
                    label={t("Folder")}
                    hint={t("A path below the import root, as the OPIP containers see it.")}
                    error={errors.folder_path?.message}
                  >
                    {(props) => (
                      <input
                        {...props}
                        placeholder="/data/incoming/cluster-name"
                        {...register("folder_path")}
                      />
                    )}
                  </Field>
                </div>
                <div className="pt-6">
                  <Button
                    aria-expanded={browsing}
                    onClick={() => {
                      setBrowsing(!browsing);
                    }}
                  >
                    {t("Browse")}
                  </Button>
                </div>
              </div>
              {browsing && (
                <FolderPicker
                  onClose={() => {
                    setBrowsing(false);
                  }}
                  onSelect={(path) => {
                    setValue("folder_path", path, { shouldDirty: true, shouldValidate: true });
                  }}
                />
              )}
              <label className="flex items-center gap-2">
                <input type="checkbox" className="accent-observed" {...register("auto_import")} />
                {t("Import new files automatically")}
              </label>
              {autoImport && (
                <div className="max-w-56">
                  {number("import_interval_minutes", t("Check every (minutes)"))}
                </div>
              )}
            </>
          )}
        </div>
        {cluster && cluster.source_type !== "synthetic" && (
          <TestSource clusterId={cluster.cluster_id} disabled={isDirty} />
        )}
      </Panel>
      <Panel title={t("Thresholds")}>
        <div className={grid}>
          {number("cpu_warning_pct", t("CPU warning (%)"), t("Request compared with allocatable."))}
          {number(
            "memory_warning_pct",
            t("Memory warning (%)"),
            t("Request compared with allocatable."),
          )}
          {number(
            "pod_warning_pct",
            t("Pod warning (%)"),
            t("Running pods compared with the limit."),
          )}
          {number(
            "min_coverage_pct",
            t("Minimum coverage (%)"),
            t("Lower data coverage is flagged."),
          )}
          {number(
            "headroom_pct",
            t("Capacity headroom (%)"),
            t("Kept free on every node when forecasts count worker nodes."),
          )}
        </div>
      </Panel>
      <Panel title={t("Hardware")}>
        <div className={grid}>
          {text(
            "worker_model",
            t("Worker model"),
            t("For your information. Capacity comes from metrics."),
          )}
          {(
            [
              ["cpu_cores_per_node", t("CPU cores per node")],
              ["memory_gib_per_node", t("Memory per node (GiB)")],
            ] as const
          ).map(([name, label]) => (
            <Field key={name} label={label} hint={t("Optional.")} error={errors[name]?.message}>
              {(props) => (
                <input
                  type="number"
                  step="any"
                  {...props}
                  {...register(name, { setValueAs: emptyAsNull })}
                />
              )}
            </Field>
          ))}
        </div>
      </Panel>
      <ActionError error={save.error} />
      <div className="flex gap-3">
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {cluster ? t("Save changes") : t("Add cluster")}
        </Button>
        <Link to="/settings/clusters" className={buttonClass()}>
          {t("Cancel")}
        </Link>
      </div>
    </form>
  );
}

export function NewClusterPage() {
  return (
    <Page
      title={t("Add a cluster")}
      description={t("Describe the cluster and where its data comes from.")}
    >
      <ClusterEditor cluster={null} />
    </Page>
  );
}

export function EditClusterPage() {
  const { id = "" } = useParams();
  const query = useCluster(id);
  return (
    <Page
      title={t("Edit {display_name}", { display_name: query.data?.display_name ?? id })}
      description={t("Cluster {id}", { id })}
    >
      <QueryView query={query} label={t("Loading cluster")}>
        {(cluster) => <ClusterEditor key={cluster.id} cluster={cluster} />}
      </QueryView>
    </Page>
  );
}
