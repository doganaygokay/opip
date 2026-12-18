import { type SubmitEvent, useState } from "react";
import { isActive, useJobs } from "../hooks/useJobs";
import { useStartOptimization } from "../hooks/useOptimization";
import { t, tm } from "../i18n";
import type { Cluster } from "../types/api";
import { JobProgress } from "./JobList";
import { ActionError, Button, Field } from "./ui";

const PERIODS = [7, 14, 28, 60, 90];
const MARGINS = [10, 20, 30, 50, 100];
const NAMESPACE = /^[a-z0-9*?-]{1,63}$/;

interface MarginProps {
  label: string;
  hint: string;
  value: string;
  onChange: (value: string) => void;
}

function MarginField({ label, hint, value, onChange }: MarginProps) {
  return (
    <Field label={label} hint={hint}>
      {(props) => (
        <select
          {...props}
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        >
          {MARGINS.map((margin) => (
            <option key={margin} value={margin}>
              {t("{margin}%", { margin })}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

interface AnalysisFormProps {
  clusters: Cluster[];
  initial: Cluster;
  onStart: (clusterId: string) => void;
}

export function AnalysisForm({ clusters, initial, onStart }: AnalysisFormProps) {
  const [clusterId, setClusterId] = useState(initial.cluster_id);
  const [days, setDays] = useState("28");
  const [cpuMargin, setCpuMargin] = useState("20");
  const [memoryMargin, setMemoryMargin] = useState("20");
  const [critical, setCritical] = useState("");
  const start = useStartOptimization();
  const { data: jobs = [] } = useJobs();
  const started = jobs.find(({ id }) => id === start.data?.id);

  const patterns = critical.split(/[\s,]+/).filter(Boolean);
  const wrong = patterns.find((pattern) => !NAMESPACE.test(pattern));

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    if (wrong) return;
    start.mutate(
      {
        cluster_id: clusterId,
        days: Number(days),
        cpu_margin_pct: Number(cpuMargin),
        memory_margin_pct: Number(memoryMargin),
        critical_namespaces: patterns,
      },
      {
        onSuccess: () => {
          onStart(clusterId);
        },
      },
    );
  };

  return (
    <form onSubmit={submit} className="space-y-4 p-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label={t("Cluster to analyse")}>
          {(props) => (
            <select
              {...props}
              value={clusterId}
              onChange={(event) => {
                setClusterId(event.target.value);
              }}
            >
              {clusters.map(({ cluster_id, display_name }) => (
                <option key={cluster_id} value={cluster_id}>
                  {display_name}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label={t("Measurements to use")} hint={t("14 days or more are better.")}>
          {(props) => (
            <select
              {...props}
              value={days}
              onChange={(event) => {
                setDays(event.target.value);
              }}
            >
              {PERIODS.map((value) => (
                <option key={value} value={value}>
                  {t("Last {value} days", { value })}
                </option>
              ))}
            </select>
          )}
        </Field>
        <MarginField
          label={t("CPU safety margin")}
          hint={t("Added to the 95th percentile.")}
          value={cpuMargin}
          onChange={setCpuMargin}
        />
        <MarginField
          label={t("Memory safety margin")}
          hint={t("Added to the highest usage.")}
          value={memoryMargin}
          onChange={setMemoryMargin}
        />
      </div>
      <div className="max-w-xl">
        <Field
          label={t("Critical namespaces")}
          hint={t(
            "Optional, such as payments-*, separated by commas. They get CPU for the 99th percentile.",
          )}
          error={wrong && t("{name} is not a namespace or a pattern with * and ?", { name: wrong })}
        >
          {(props) => (
            <input
              {...props}
              value={critical}
              onChange={(event) => {
                setCritical(event.target.value);
              }}
            />
          )}
        </Field>
      </div>
      <Button type="submit" variant="primary" disabled={start.isPending}>
        {t("Analyse workloads")}
      </Button>
      <ActionError error={start.error} />
      {started?.status === "failed" && (
        <ActionError
          error={new Error(started.error ? tm(started.error) : t("The analysis failed."))}
        />
      )}
      {started && isActive(started) && <JobProgress job={started} />}
    </form>
  );
}
