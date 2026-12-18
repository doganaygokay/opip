import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useState } from "react";
import { type Control, useFieldArray, useForm, useWatch } from "react-hook-form";
import { useEstimate, useGenerate } from "../hooks/useData";
import type { Preset, SyntheticParams } from "../types/api";
import { formatBytes, formatCount, formatPercent } from "../utils/format";
import { TIMEZONES } from "../utils/forms";
import {
  BEHAVIOR_FIELDS,
  CLUSTER_FIELDS,
  finalShares,
  NEW_CLUSTER_VALUES,
  nextClusterId,
  type SyntheticForm,
  syntheticSchema,
  toSyntheticForm,
  toSyntheticParams,
} from "../utils/syntheticForm";
import { Panel } from "./Page";
import { ActionError, Button, Field } from "./ui";
import { t, tm } from "../i18n";

const ESTIMATE_DELAY_MS = 400;
const RESOLUTIONS = [
  [5, t("5 minutes")],
  [15, t("15 minutes")],
  [60, t("1 hour")],
] as const;
const grid = "grid gap-5 sm:grid-cols-2 lg:grid-cols-4";

/** Size of the dataset, asked from the backend once typing pauses. */
function EstimateLine({ control }: { control: Control<SyntheticForm> }) {
  const values = useWatch({ control });
  const [params, setParams] = useState<SyntheticParams | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => {
      const parsed = syntheticSchema.safeParse(values);
      setParams(parsed.success ? toSyntheticParams(parsed.data) : null);
    }, ESTIMATE_DELAY_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [values]);
  const { data, error } = useEstimate(params);
  if (error) return <ActionError error={error} />;
  if (!params || !data) return <p className="text-sm text-muted">{t("No size estimate yet")}</p>;
  const tooLarge = data.records > data.max_records;
  return (
    <p className={`text-sm tabular-nums ${tooLarge ? "text-bad" : "text-muted"}`}>
      {t("About {records} records and {size} in the database.", {
        records: formatCount(data.records),
        size: formatBytes(data.database_bytes),
      })}
      {tooLarge &&
        ` ${t("The limit is {limit}. Use fewer days, workloads or a coarser resolution.", { limit: formatCount(data.max_records) })}`}
    </p>
  );
}

/** Long histories can outgrow a cluster; better to see that before generating. */
function FinalState({ control, index }: { control: Control<SyntheticForm>; index: number }) {
  const [cluster, days] = useWatch({ control, name: [`clusters.${index}`, "days"] });
  const shares = finalShares(cluster, days);
  if (!Object.values(shares).every(Number.isFinite)) return null;
  const over = Object.values(shares).some((share) => share > 100);
  return (
    <p className="mt-4 text-sm text-muted tabular-nums">
      {t(
        "After {days} days, growth alone leads to {cpu} of CPU, {memory} of memory and {pods} of pod capacity.",
        {
          days,
          cpu: formatPercent(shares.cpu),
          memory: formatPercent(shares.memory),
          pods: formatPercent(shares.pods),
        },
      )}
      {over &&
        ` ${t("Above 100%, part of the pods stays pending: add nodes or lower the growth.")}`}
    </p>
  );
}

interface SyntheticEditorProps {
  presets: Preset[];
  /** Settings to start from instead of the first scenario. */
  initial: SyntheticParams | null;
}

export function SyntheticEditor({ presets, initial }: SyntheticEditorProps) {
  const generate = useGenerate();
  // A preset carries the current time as its end; leaving it empty keeps it current.
  const fromPreset = (preset: Preset) => ({ ...toSyntheticForm(preset.params), end_at: "" });
  const first = presets.find(({ scenario }) => scenario === "slow_growth") ?? presets[0];
  const { register, handleSubmit, control, reset, getValues, formState } = useForm<SyntheticForm>({
    resolver: zodResolver(syntheticSchema),
    defaultValues: initial ? toSyntheticForm(initial) : first && fromPreset(first),
  });
  const { errors } = formState;
  const clusters = useFieldArray({ control, name: "clusters" });
  const scenario = useWatch({ control, name: "scenario" });

  const choose = (name: string) => {
    const preset = presets.find((item) => item.scenario === name);
    if (!preset) return;
    const { days, seed, end_at } = getValues();
    reset({ ...fromPreset(preset), days, seed, end_at });
  };

  const submit = handleSubmit((form) => {
    generate.mutate(toSyntheticParams(form));
  });

  const resolution = (
    name: "resolution_minutes" | "workload_resolution_minutes",
    label: string,
  ) => (
    <Field label={label} error={errors[name]?.message}>
      {(props) => (
        <select {...props} {...register(name, { valueAsNumber: true })}>
          {RESOLUTIONS.map(([minutes, text]) => (
            <option key={minutes} value={minutes}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Field>
  );

  return (
    <form noValidate onSubmit={(event) => void submit(event)}>
      <Panel title={t("New dataset")}>
        <div className="space-y-6 p-5">
          <div className={grid}>
            <div className="sm:col-span-2">
              <Field
                label={t("Scenario")}
                hint={tm(presets.find((item) => item.scenario === scenario)?.description ?? "")}
              >
                {(props) => (
                  <select
                    {...props}
                    value={scenario}
                    onChange={(event) => {
                      choose(event.target.value);
                    }}
                  >
                    {presets.map((preset) => (
                      <option key={preset.scenario} value={preset.scenario}>
                        {tm(preset.title)}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            </div>
            <div className="sm:col-span-2">
              <Field label={t("Dataset name")} error={errors.name?.message}>
                {(props) => <input {...props} {...register("name")} />}
              </Field>
            </div>
            <Field label={t("Days of history")} hint={t("14 to 365.")} error={errors.days?.message}>
              {(props) => (
                <input
                  type="number"
                  min={14}
                  max={365}
                  {...props}
                  {...register("days", { valueAsNumber: true })}
                />
              )}
            </Field>
            <Field
              label={t("End of history (UTC)")}
              hint={t("Empty: the last full hour.")}
              error={errors.end_at?.message}
            >
              {(props) => <input type="datetime-local" {...props} {...register("end_at")} />}
            </Field>
            <Field
              label={t("Seed")}
              hint={t("The same seed, settings and end give the same data.")}
              error={errors.seed?.message}
            >
              {(props) => (
                <input type="number" {...props} {...register("seed", { valueAsNumber: true })} />
              )}
            </Field>
            <Field
              label={t("Time zone")}
              hint={t("Decides when days start and end.")}
              error={errors.timezone?.message}
            >
              {(props) => <input {...props} list="timezones" {...register("timezone")} />}
            </Field>
            {resolution("resolution_minutes", t("Cluster and node interval"))}
            {resolution("workload_resolution_minutes", t("Workload interval"))}
          </div>
          <datalist id="timezones">
            {TIMEZONES.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          {clusters.fields.map((field, index) => (
            <fieldset key={field.id} className="rounded border border-line px-4 pt-2 pb-4">
              <legend className="px-1 font-medium">
                {t("Cluster {index}", { index: index + 1 })}
              </legend>
              <div className={grid}>
                <Field
                  label={t("Identifier")}
                  error={errors.clusters?.[index]?.cluster_id?.message}
                  hint={t("Created when it does not exist.")}
                >
                  {(props) => <input {...props} {...register(`clusters.${index}.cluster_id`)} />}
                </Field>
                {CLUSTER_FIELDS.map(([name, label]) => (
                  <Field key={name} label={label} error={errors.clusters?.[index]?.[name]?.message}>
                    {(props) => (
                      <input
                        type="number"
                        step="any"
                        {...props}
                        {...register(`clusters.${index}.${name}`, { valueAsNumber: true })}
                      />
                    )}
                  </Field>
                ))}
              </div>
              <FinalState control={control} index={index} />
              {clusters.fields.length > 1 && (
                <div className="mt-4">
                  <Button
                    aria-label={t("Remove cluster {index}", { index: String(index + 1) })}
                    onClick={() => {
                      clusters.remove(index);
                    }}
                  >
                    {t("Remove")}
                  </Button>
                </div>
              )}
            </fieldset>
          ))}
          {clusters.fields.length < 10 && (
            <Button
              onClick={() => {
                const used = getValues("clusters").map(({ cluster_id }) => cluster_id);
                clusters.append({ ...NEW_CLUSTER_VALUES, cluster_id: nextClusterId(used) });
              }}
            >
              {t("Add another cluster")}
            </Button>
          )}
          <details open={BEHAVIOR_FIELDS.some(([name]) => errors[name]) || undefined}>
            <summary className="cursor-pointer font-medium">
              {t("Demand, workloads and defects")}
            </summary>
            <div className={`${grid} mt-4`}>
              {BEHAVIOR_FIELDS.map(([name, label, hint]) => (
                <Field key={name} label={label} hint={hint} error={errors[name]?.message}>
                  {(props) => (
                    <input
                      type="number"
                      step="any"
                      {...props}
                      {...register(name, { valueAsNumber: true })}
                    />
                  )}
                </Field>
              ))}
            </div>
          </details>
        </div>
        <div className="space-y-3 border-t border-line p-5">
          <EstimateLine control={control} />
          <ActionError error={generate.error} />
          <Button type="submit" variant="primary" disabled={generate.isPending}>
            {t("Generate dataset")}
          </Button>
        </div>
      </Panel>
    </form>
  );
}
