import { CircleCheck, CircleSlash, CircleX, LoaderCircle } from "lucide-react";
import { isActive, useCancelJob, useJobs } from "../hooks/useJobs";
import type { Job } from "../types/api";
import { formatCount, formatPercent, formatTime } from "../utils/format";
import { Panel } from "./Page";
import { EmptyState, QueryView } from "./QueryState";
import { ActionError, Button } from "./ui";
import { plural, t, tm } from "../i18n";

const TITLES = {
  import: t("Import"),
  generate: t("Generate"),
  delete_dataset: t("Delete"),
  forecast: t("Forecast"),
  backtest: t("Test models"),
  optimize: t("Analyse workloads"),
};
const ENDED = {
  completed: { icon: CircleCheck, label: t("Completed"), color: "text-ok" },
  failed: { icon: CircleX, label: t("Failed"), color: "text-bad" },
  cancelled: { icon: CircleSlash, label: t("Cancelled"), color: "text-muted" },
};

function outcome({ type, result }: Job): string | null {
  if ((type !== "import" && type !== "generate") || !result) return null;
  const count = (name: string) => Number(result[name] ?? 0);
  const imported = count("batches_imported");
  const skipped = count("batches_skipped");
  const rejected = count("batches_rejected");
  const parts = [
    plural(
      imported,
      "{count} batch with {records} records imported",
      "{count} batches with {records} records imported",
      { records: formatCount(count("records_imported")) },
    ),
  ];
  if (skipped > 0) parts.push(t("{count} already known", { count: formatCount(skipped) }));
  if (rejected > 0) parts.push(t("{count} rejected", { count: formatCount(rejected) }));
  return parts.join(", ");
}

export function JobProgress({ job }: { job: Job }) {
  const cancel = useCancelJob();
  const percent = Math.floor(job.progress * 100);
  const label =
    job.status === "queued"
      ? t("Waiting for the worker")
      : job.message
        ? tm(job.message)
        : t("Starting");
  return (
    <div>
      <div className="flex items-center gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex justify-between gap-4 text-sm tabular-nums">
            <span>{job.cancel_requested ? t("Stopping") : label}</span>
            <span>{formatPercent(percent)}</span>
          </div>
          <div
            role="progressbar"
            aria-label={
              job.subject
                ? t("Progress of {name}", { name: job.subject })
                : t("Progress of the job")
            }
            aria-valuenow={percent}
            className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-line"
          >
            <div
              className="h-full bg-ink transition-[width]"
              style={{ width: `${String(percent)}%` }}
            />
          </div>
        </div>
        <Button
          disabled={job.cancel_requested || cancel.isPending}
          onClick={() => {
            cancel.mutate(job.id);
          }}
        >
          {t("Cancel")}
        </Button>
      </div>
      <ActionError error={cancel.error} />
    </div>
  );
}

function JobRow({ job }: { job: Job }) {
  const title = `${TITLES[job.type]} ${job.subject ?? ""}`;
  if (job.status === "queued" || job.status === "running") {
    return (
      <li className="px-5 py-4">
        <p className="mb-2 flex items-center gap-2 font-medium">
          <LoaderCircle className="size-4 animate-spin text-muted" aria-hidden="true" />
          {title}
        </p>
        <JobProgress job={job} />
      </li>
    );
  }
  const { icon: Icon, label, color } = ENDED[job.status];
  return (
    <li className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-5 py-3">
      <div>
        <p className="font-medium">{title}</p>
        <p className="text-sm text-muted tabular-nums">
          {job.error ? tm(job.error) : outcome(job)}
        </p>
      </div>
      <p className="flex items-center gap-4 text-sm">
        <span className={`inline-flex items-center gap-1.5 font-medium ${color}`}>
          <Icon className="size-4" aria-hidden="true" />
          {label}
        </span>
        {job.finished_at && <span className="text-muted">{formatTime(job.finished_at)}</span>}
      </p>
    </li>
  );
}

/** Active jobs and the latest finished ones of the given types. */
export function JobList({ types, empty }: { types: Job["type"][]; empty: string }) {
  const jobs = useJobs();
  return (
    <Panel title={t("Jobs")}>
      <QueryView query={jobs} label={t("Loading jobs")}>
        {(data) => {
          const own = data.filter((job) => types.includes(job.type));
          const shown = [
            ...own.filter(isActive),
            ...own.filter((job) => !isActive(job)).slice(0, 3),
          ];
          if (shown.length === 0)
            return <EmptyState title={t("No recent jobs")}>{empty}</EmptyState>;
          return (
            <ul className="divide-y divide-line">
              {shown.map((job) => (
                <JobRow key={job.id} job={job} />
              ))}
            </ul>
          );
        }}
      </QueryView>
    </Panel>
  );
}
