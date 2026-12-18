import { CircleCheck, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { ClusterQuality, LevelQuality } from "../types/api";
import { formatCount, formatCoverage, formatInterval, formatTime } from "../utils/format";
import { Panel } from "./Page";
import { EmptyState } from "./QueryState";
import { Facts, RowHeader, SourceLabel, Table } from "./ui";
import { plural, t } from "../i18n";

const LEVELS = {
  cluster: t("Cluster metrics"),
  node: t("Node metrics"),
  workload: t("Workload metrics"),
};
const COLUMNS = [
  t("Level"),
  t("Coverage"),
  t("Records"),
  t("Missing"),
  t("Suspect"),
  t("Series"),
  t("Interval"),
  t("First and last"),
];

function Verdict({ good, children }: { good: boolean; children: ReactNode }) {
  const Icon = good ? CircleCheck : TriangleAlert;
  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium ${good ? "text-ok" : "text-bad"}`}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      <span>{children}</span>
    </span>
  );
}

function Completeness({ quality }: { quality: ClusterQuality }) {
  const minimum = quality.min_coverage_pct;
  return (
    <Table
      label={t("Completeness of {display_name}", { display_name: quality.display_name })}
      columns={COLUMNS}
    >
      {quality.levels.map((level) => (
        <tr key={level.level} className="tabular-nums">
          <RowHeader>{LEVELS[level.level]}</RowHeader>
          <td className="whitespace-nowrap">
            <Verdict good={level.coverage_pct >= minimum}>
              {formatCoverage(level.coverage_pct)}
              {level.coverage_pct < minimum && `, ${t("below {minimum}%", { minimum })}`}
            </Verdict>
          </td>
          <td className="whitespace-nowrap">
            {t("{actual_records} of {expected_records}", {
              actual_records: formatCount(level.actual_records),
              expected_records: formatCount(level.expected_records),
            })}
          </td>
          <td>{formatCount(level.expected_records - level.actual_records)}</td>
          <td>{formatCount(level.suspect_records)}</td>
          <td>{formatCount(level.series_count)}</td>
          <td className="whitespace-nowrap">{formatInterval(level.interval_seconds)}</td>
          <td className="whitespace-nowrap">
            {formatTime(level.first_timestamp)}
            <br />
            {formatTime(level.last_timestamp)}
          </td>
        </tr>
      ))}
    </Table>
  );
}

function Findings({ levels }: { levels: LevelQuality[] }) {
  const incomplete = levels.filter((level) => level.missing_metrics.length > 0);
  const interrupted = levels.filter((level) => level.gap_count > 0);
  if (incomplete.length === 0 && interrupted.length === 0) return null;
  return (
    <div className="space-y-3 border-t border-line p-5 text-sm">
      {incomplete.map(({ level, missing_metrics }) => (
        <p key={level}>
          <span className="font-medium">
            {t("{value} never received:", { value: LEVELS[level] })}
          </span>{" "}
          {missing_metrics.join(", ")}
        </p>
      ))}
      {interrupted.map(({ level, gap_count: count, gaps }) => (
        <details key={level}>
          <summary className="cursor-pointer font-medium">
            {LEVELS[level]}:{" "}
            {plural(count, "{count} gap without any data", "{count} gaps without any data")}
          </summary>
          <ul className="mt-2 space-y-1 pl-5 text-muted tabular-nums">
            {gaps.map(({ start, end }) => (
              <li key={start}>
                {t("{start} to {end}", { start: formatTime(start), end: formatTime(end) })}
              </li>
            ))}
            {count > gaps.length && <li>{t("Only the longest gaps are listed.")}</li>}
          </ul>
        </details>
      ))}
    </div>
  );
}

export function QualitySummary({ quality, title }: { quality: ClusterQuality; title: string }) {
  const { cluster_id, stale, batches_rejected: rejected, last_import_success_at } = quality;
  return (
    <Panel title={title}>
      <Facts
        items={[
          [t("Data source"), <SourceLabel key="source" dataset={quality.dataset} />],
          [t("Source folder"), quality.source_folder ?? t("None (generator)")],
          [
            t("Last successful import"),
            last_import_success_at ? formatTime(last_import_success_at) : t("Never"),
          ],
          [
            t("Freshness"),
            stale === null ? (
              t("Not applicable")
            ) : (
              <Verdict key="stale" good={!stale}>
                {stale ? t("Stale") : t("Up to date")}
              </Verdict>
            ),
          ],
          [t("Batches imported"), formatCount(quality.batches_imported)],
          [
            t("Batches rejected"),
            rejected === 0 ? (
              "0"
            ) : (
              <Link
                key="rejected"
                to={`/data/history?cluster=${cluster_id}&status=rejected`}
                className="text-observed underline underline-offset-4"
              >
                {formatCount(rejected)}
              </Link>
            ),
          ],
          [t("Invalid records"), formatCount(quality.records_invalid)],
          [t("Duplicate records"), formatCount(quality.records_duplicate)],
        ]}
      />
      <div className="border-t border-line">
        {quality.levels.length === 0 ? (
          <EmptyState title={t("Nothing to check yet")}>
            {t("Completeness is calculated after the first successful import.")}
          </EmptyState>
        ) : (
          <Completeness quality={quality} />
        )}
      </div>
      <Findings levels={quality.levels} />
    </Panel>
  );
}
