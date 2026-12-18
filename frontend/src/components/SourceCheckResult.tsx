import { CircleCheck, CircleX } from "lucide-react";
import type { SourceCheck } from "../types/api";
import { formatCount, formatTime } from "../utils/format";
import { t, tm } from "../i18n";

export function SourceCheckResult({ check }: { check: SourceCheck }) {
  const Icon = check.ok ? CircleCheck : CircleX;
  const details = [
    t("{batches_found} batches, {batches_new} new", {
      batches_found: formatCount(check.batches_found),
      batches_new: formatCount(check.batches_new),
    }),
    t("{files_found} data files", { files_found: formatCount(check.files_found) }),
    check.unreadable_manifests > 0 &&
      t("{unreadable_manifests} manifests that cannot be used", {
        unreadable_manifests: formatCount(check.unreadable_manifests),
      }),
    check.first_timestamp &&
      check.last_timestamp &&
      t("{first_timestamp} to {last_timestamp}", {
        first_timestamp: formatTime(check.first_timestamp),
        last_timestamp: formatTime(check.last_timestamp),
      }),
  ].filter(Boolean);
  return (
    <div role="status" className="flex gap-2 text-sm">
      <Icon
        className={`mt-0.5 size-4 shrink-0 ${check.ok ? "text-ok" : "text-bad"}`}
        aria-hidden="true"
      />
      <div>
        <p className="font-medium">{tm(check.message)}</p>
        {check.folder_path && <p className="break-all text-muted">{check.folder_path}</p>}
        {check.batches_found > 0 && <p className="text-muted tabular-nums">{details.join(", ")}</p>}
      </div>
    </div>
  );
}
