import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";

/** Business events of the data that is shown for a cluster, oldest first. */
export function useEvents(clusterId: string) {
  return useQuery({
    queryKey: ["events", clusterId],
    queryFn: ({ signal }) => api.events(clusterId, signal),
  });
}

/** Unusual days without an event. Read from the whole history, so it takes a moment. */
export function useEventSuggestions(clusterId: string) {
  return useQuery({
    queryKey: ["events", clusterId, "suggestions"],
    queryFn: ({ signal }) => api.eventSuggestions(clusterId, signal),
  });
}

export function useSaveEvent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.saveEvent,
    onSettled: () => client.invalidateQueries({ queryKey: ["events"] }),
  });
}

export function useDeleteEvent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteEvent,
    onSettled: () => client.invalidateQueries({ queryKey: ["events"] }),
  });
}
