import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api } from "../services/api";
import type { Job } from "../types/api";

const ACTIVE_MS = 1_000;
const IDLE_MS = 15_000;

export const isActive = (job: Job) => job.status === "queued" || job.status === "running";

/** Recent jobs, polled quickly while one is active. */
export function useJobs() {
  return useQuery({
    queryKey: ["jobs"],
    queryFn: ({ signal }) => api.jobs(signal),
    refetchInterval: (query) => (query.state.data?.some(isActive) ? ACTIVE_MS : IDLE_MS),
  });
}

/** Reloads everything else as soon as a job ends. Used once, in the layout. */
export function useRefreshAfterJobs() {
  const client = useQueryClient();
  const { data } = useJobs();
  const active = useRef<string[]>([]);
  useEffect(() => {
    if (!data) return;
    const now = data.filter(isActive).map((job) => job.id);
    if (active.current.some((id) => !now.includes(id))) {
      void client.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== "jobs" });
    }
    active.current = now;
  }, [data, client]);
}

export function useCancelJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.cancelJob,
    onSettled: () => client.invalidateQueries({ queryKey: ["jobs"] }),
  });
}
