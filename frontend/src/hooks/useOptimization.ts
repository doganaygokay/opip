import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { OptimizationFilters } from "../types/api";

/** Everything below "optimization" is reloaded when a job ends. */
export function useOptimizationSummary(filters: OptimizationFilters) {
  return useQuery({
    queryKey: ["optimization", "summary", filters],
    queryFn: ({ signal }) => api.optimizationSummary(filters, signal),
    placeholderData: keepPreviousData,
  });
}

export function useRecommendations(filters: OptimizationFilters, limit: number, offset: number) {
  return useQuery({
    queryKey: ["optimization", "list", filters, limit, offset],
    queryFn: ({ signal }) => api.recommendations(filters, limit, offset, signal),
    placeholderData: keepPreviousData,
  });
}

export function useRecommendation(id: number) {
  return useQuery({
    queryKey: ["optimization", "one", id],
    queryFn: ({ signal }) => api.recommendation(id, signal),
  });
}

export function useContainerUsage(id: number) {
  return useQuery({
    queryKey: ["optimization", "usage", id],
    queryFn: ({ signal }) => api.containerUsage(id, signal),
  });
}

export function useStartOptimization() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.startOptimization,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}
