import {
  keepPreviousData,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api } from "../services/api";
import type { PoolComparison, RemainingParams } from "../types/api";

/** Application groups of a cluster and what they use, counted back from the newest measurement. */
export function useGroups(clusterId: string, days: number, environment: string) {
  return useQuery({
    queryKey: ["growth", clusterId, "groups", days, environment],
    queryFn: ({ signal }) => api.groups(clusterId, days, environment, signal),
    placeholderData: keepPreviousData,
  });
}

/** Namespace lifecycles, opening rates and how many more namespaces fit (ADR 016). */
export function useNamespaceCapacity(
  clusterId: string,
  params: { days: number; window_days: number; threshold_pct: number; reserve_pct: number },
) {
  return useQuery({
    queryKey: ["growth", clusterId, "namespaces", params],
    queryFn: ({ signal }) => api.namespaceCapacity(clusterId, params, signal),
    placeholderData: keepPreviousData,
  });
}

const remainingQuery = (clusterId: string, params: RemainingParams | null, enabled: boolean) => ({
  queryKey: ["growth", clusterId, "remaining", params],
  queryFn: ({ signal }: { signal: AbortSignal }) =>
    api.remainingCapacity(clusterId, params as RemainingParams, signal),
  enabled: enabled && params !== null,
  placeholderData: keepPreviousData,
});

/** How many more groups fit (ADR 017). Off without valid settings or without permission. */
export function useRemainingCapacity(
  clusterId: string,
  params: RemainingParams | null,
  enabled: boolean,
) {
  return useQuery(remainingQuery(clusterId, params, enabled));
}

/** The same for several clusters; shares the cache with useRemainingCapacity. */
export function useRemainingCapacities(clusterIds: string[], params: RemainingParams | null) {
  return useQueries({ queries: clusterIds.map((id) => remainingQuery(id, params, true)) });
}

export function useMappings(clusterId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["growth", clusterId, "mappings"],
    queryFn: ({ signal }) => api.mappings(clusterId, signal),
    enabled,
  });
}

export function useSaveMapping() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.saveMapping,
    onSettled: () => client.invalidateQueries({ queryKey: ["growth"] }),
  });
}

export function useDeleteMapping() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteMapping,
    onSettled: () => client.invalidateQueries({ queryKey: ["growth"] }),
  });
}

/** Calculated on request; nothing is stored. */
export function useScenario() {
  return useMutation({ mutationFn: api.scenario });
}

export function usePools() {
  return useQuery({
    queryKey: ["pools"],
    queryFn: ({ signal }) => api.pools(signal),
  });
}

export function useSavePool() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.savePool,
    onSettled: () => client.invalidateQueries({ queryKey: ["pools"] }),
  });
}

export function useDeletePool() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deletePool,
    onSettled: () => client.invalidateQueries({ queryKey: ["pools"] }),
  });
}

export function useSnapshots(id: number) {
  return useQuery({
    queryKey: ["pools", id, "snapshots"],
    queryFn: ({ signal }) => api.snapshots(id, signal),
  });
}

function useInvalidatePools() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ["pools"] });
}

export function useSaveSnapshot() {
  const settled = useInvalidatePools();
  return useMutation({ mutationFn: api.saveSnapshot, onSettled: settled });
}

export function useImportSnapshots() {
  const settled = useInvalidatePools();
  return useMutation({ mutationFn: api.importSnapshots, onSettled: settled });
}

export function useDeleteSnapshot() {
  const settled = useInvalidatePools();
  return useMutation({ mutationFn: api.deleteSnapshot, onSettled: settled });
}

export function usePoolForecast(id: number, comparison: PoolComparison) {
  return useQuery({
    queryKey: ["pools", id, "forecast", comparison],
    queryFn: ({ signal }) => api.poolForecast(id, comparison, signal),
    placeholderData: keepPreviousData,
  });
}
