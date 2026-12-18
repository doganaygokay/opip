import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";

/** Stored tests of a cluster, newest first. Reloaded when a job ends. */
export function useBacktests(clusterId: string) {
  return useQuery({
    queryKey: ["backtests", clusterId],
    queryFn: ({ signal }) => api.backtests(clusterId, signal),
  });
}

export function useBacktest(id: string) {
  return useQuery({
    queryKey: ["backtest", id],
    queryFn: ({ signal }) => api.backtest(id, signal),
  });
}

export function useBacktestScores(id: string, metric: string, horizonDays: number) {
  return useQuery({
    queryKey: ["backtest", id, "scores", metric, horizonDays],
    queryFn: ({ signal }) => api.backtestScores(id, metric, horizonDays, signal),
    placeholderData: keepPreviousData,
  });
}

export function useStartBacktest() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.startBacktest,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

export function useDeleteBacktest() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteBacktest,
    onSettled: () => client.invalidateQueries({ queryKey: ["backtests"] }),
  });
}
