import { LineChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import {
  connect,
  type ECharts,
  type EChartsCoreOption,
  init,
  registerLocale,
  use as register,
} from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import { locale } from "../i18n";

register([LineChart, GridComponent, MarkLineComponent, TooltipComponent, CanvasRenderer]);

/** Names on the time axis, in the language of the page. The first of January 2024 was a Monday. */
const names = (options: Intl.DateTimeFormatOptions, count: number, month: boolean) =>
  Array.from({ length: count }, (_, index) =>
    new Intl.DateTimeFormat(locale, options).format(
      month ? new Date(2024, index, 1) : new Date(2023, 11, 31 + index),
    ),
  );
// ECharts takes everything that is missing here from English.
const texts = {
  time: {
    month: names({ month: "long" }, 12, true),
    monthAbbr: names({ month: "short" }, 12, true),
    dayOfWeek: names({ weekday: "long" }, 7, false),
    dayOfWeekAbbr: names({ weekday: "short" }, 7, false),
  },
};
registerLocale("OPIP", texts as Parameters<typeof registerLocale>[1]);

// Charts below each other show their tooltips for the same moment.
const GROUP = "history";
connect(GROUP);

interface ChartProps {
  option: EChartsCoreOption;
  label: string;
  tall?: boolean;
}

/** Loaded on demand, because ECharts is larger than the rest of the application. */
export default function Chart({ option, label, tall = false }: ChartProps) {
  const element = useRef<HTMLDivElement>(null);
  const chart = useRef<ECharts>(null);

  useEffect(() => {
    if (!element.current) return;
    const instance = init(element.current, undefined, { locale: "OPIP" });
    instance.group = GROUP;
    chart.current = instance;
    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(element.current);
    return () => {
      observer.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true });
  }, [option]);

  return (
    <div
      ref={element}
      role="img"
      aria-label={label}
      className={`w-full ${tall ? "h-80" : "h-64"}`}
    />
  );
}
