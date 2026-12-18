import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { ImportFilter, SyntheticParams } from "../types/api";

const REFRESH_MS = 60_000;

export function useSummaries() {
  return useQuery({
    queryKey: ["summaries"],
    queryFn: ({ signal }) => api.summaries(signal),
    refetchInterval: REFRESH_MS,
  });
}

export function useQuality(clusterId?: string) {
  return useQuery({
    queryKey: ["quality", clusterId],
    queryFn: ({ signal }) => api.quality(clusterId, signal),
    refetchInterval: REFRESH_MS,
  });
}

export function useImports(filter: ImportFilter) {
  return useQuery({
    queryKey: ["imports", filter],
    queryFn: ({ signal }) => api.imports(filter, signal),
    placeholderData: keepPreviousData,
  });
}

export function useImportDetail(id: number) {
  return useQuery({
    queryKey: ["imports", id],
    queryFn: ({ signal }) => api.importDetail(id, signal),
  });
}

export function useStartImport() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.startImport,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

export function usePresets() {
  return useQuery({
    queryKey: ["presets"],
    queryFn: ({ signal }) => api.presets(signal),
    staleTime: Infinity,
  });
}

/** Size of the dataset these parameters describe; null while they are incomplete. */
export function useEstimate(params: SyntheticParams | null) {
  return useQuery({
    queryKey: ["estimate", params],
    queryFn: ({ signal }) => api.estimate(params as SyntheticParams, signal),
    enabled: params !== null,
    placeholderData: keepPreviousData,
  });
}

export function useDatasets() {
  return useQuery({ queryKey: ["datasets"], queryFn: ({ signal }) => api.datasets(signal) });
}

export function useGenerate() {
  const client = useQueryClient();
  return useMutation({ mutationFn: api.generate, onSuccess: () => client.invalidateQueries() });
}

export function useDeleteDataset() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteDataset,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}
