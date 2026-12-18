import { type LineSpec, SERIES_COLORS } from "./charts";

/** As many as there are distinguishable colors. The backend has the same limit. */
export const COMPARED_MAX = SERIES_COLORS.length;

interface Named {
  cluster_id: string;
  display_name: string;
}

/**
 * One line per cluster. A cluster keeps its color when others are added or removed, as long as
 * there are enough colors for all of them.
 */
export function comparisonLines(selected: Named[], all: Named[], metric: string): LineSpec[] {
  const colored = all.length <= COMPARED_MAX ? all : selected;
  return selected.map(({ cluster_id, display_name }) => ({
    name: display_name,
    color:
      SERIES_COLORS[colored.findIndex((item) => item.cluster_id === cluster_id)] ??
      SERIES_COLORS[0],
    metric,
    clusterId: cluster_id,
  }));
}
