import { lazy, Suspense, useMemo } from "react";
import { useColors } from "../hooks/useColors";
import type { Unit } from "../types/api";
import { buildOption, type ChartLine } from "../utils/charts";
import { Panel } from "./Page";
import { t } from "../i18n";

const Chart = lazy(() => import("./Chart"));

/** Names the lines of a chart in text, so that identity never depends on colour alone. */
export function LegendItem({ line }: { line: Pick<ChartLine, "name" | "color" | "dashed"> }) {
  return (
    <li>
      <span
        aria-hidden="true"
        className="mr-2 inline-block w-4 border-t-2 align-middle"
        style={{ borderColor: `var(${line.color})`, borderStyle: line.dashed ? "dashed" : "solid" }}
      />
      {line.name}
    </li>
  );
}

interface LinePanelProps {
  title: string;
  /** Describes the chart to screen readers; by default it points to the table of models. */
  label?: string;
  note: string;
  timestamps: string[];
  lines: ChartLine[];
  unit: Unit;
}

export function LinePanel({ title, label, note, timestamps, lines, unit }: LinePanelProps) {
  const colors = useColors();
  const option = useMemo(
    () => buildOption(timestamps, lines, unit, colors),
    [timestamps, lines, unit, colors],
  );
  return (
    <Panel title={title}>
      <div className="px-3 pt-3">
        <Suspense fallback={<div className="h-64" />}>
          <Chart
            option={option}
            label={label ?? t("{title}. The table of models has the figures.", { title })}
          />
        </Suspense>
      </div>
      <ul
        aria-label={t("Legend of {title}", { title })}
        className="flex flex-wrap gap-x-5 gap-y-1 px-5 pt-2 text-sm"
      >
        {lines.map((line) => (
          <LegendItem key={line.name} line={line} />
        ))}
      </ul>
      <p className="px-5 pt-1 pb-4 text-sm text-muted">{note}</p>
    </Panel>
  );
}
