import type { EventMarker } from "../utils/charts";
import { formatDate } from "../utils/format";
import { t } from "../i18n";

/** Names the numbered event lines of a chart. */
export function EventLegend({ events }: { events: EventMarker[] }) {
  if (events.length === 0) return null;
  return (
    <ol aria-label={t("Events in the chart")} className="flex flex-wrap gap-x-5 px-5 pt-2 text-sm">
      {events.map(({ name, starts_at }, index) => (
        <li key={`${starts_at} ${name}`}>
          <span className="font-medium">{index + 1}</span> {name}, {formatDate(starts_at)}
        </li>
      ))}
    </ol>
  );
}
