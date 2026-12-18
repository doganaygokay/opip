import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";

const POLL_MS = 15_000;

export type ComponentState = "checking" | "ok" | "down" | "unknown";

/** Polls liveness and readiness and reduces them to one state per component. */
export function useSystemStatus() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => api.health(signal),
    refetchInterval: POLL_MS,
  });
  const readiness = useQuery({
    queryKey: ["readiness"],
    queryFn: ({ signal }) => api.readiness(signal),
    refetchInterval: POLL_MS,
  });

  // After a failed refetch `data` still holds the last good answer; do not show it as current.
  const healthData = health.isError ? undefined : health.data;
  const readinessData = readiness.isError ? undefined : readiness.data;

  const backend: ComponentState = health.isPending ? "checking" : healthData ? "ok" : "down";
  let database: ComponentState;
  let schema: ComponentState;
  if (readiness.isPending) {
    database = schema = "checking";
  } else if (!readinessData) {
    database = schema = "unknown";
  } else {
    database = readinessData.database.status === "ok" ? "ok" : "down";
    schema = { ok: "ok", out_of_date: "down", unknown: "unknown" }[
      readinessData.migrations.status
    ] as ComponentState;
  }

  return {
    backend,
    database,
    schema,
    health: healthData,
    readiness: readinessData,
    checkedAt: Math.max(health.dataUpdatedAt, health.errorUpdatedAt),
  };
}
