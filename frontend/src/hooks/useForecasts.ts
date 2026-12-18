import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";

/** Stored forecasts of a cluster, newest first. Reloaded when a job ends. */
export function useForecasts(clusterId: string) {
  return useQuery({
    queryKey: ["forecasts", clusterId],
    queryFn: ({ signal }) => api.forecasts(clusterId, signal),
  });
}

export function useForecast(id: string) {
  return useQuery({
    queryKey: ["forecast", id],
    queryFn: ({ signal }) => api.forecast(id, signal),
  });
}

export function useForecastChart(id: string, metric: string, historyDays: number | undefined) {
  return useQuery({
    queryKey: ["forecast", id, "chart", metric, historyDays],
    queryFn: ({ signal }) => api.forecastChart(id, metric, historyDays, signal),
    placeholderData: keepPreviousData,
  });
}

export function useStartForecast() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.startForecast,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

export function useDeleteForecast() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteForecast,
    onSettled: () => client.invalidateQueries({ queryKey: ["forecasts"] }),
  });
}
