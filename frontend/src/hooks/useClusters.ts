import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { ClusterInput } from "../types/api";

export function useClusters() {
  return useQuery({ queryKey: ["clusters"], queryFn: ({ signal }) => api.clusters(signal) });
}

export function useCluster(id: string) {
  return useQuery({
    queryKey: ["clusters", id],
    queryFn: ({ signal }) => api.cluster(id, signal),
  });
}

/** Creates a cluster when no identifier is given, otherwise changes that cluster. */
export function useSaveCluster() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: string | null; input: Partial<ClusterInput> }) =>
      id === null
        ? api.createCluster(input as ClusterInput & { cluster_id: string })
        : api.updateCluster(id, input),
    onSuccess: () => client.invalidateQueries(),
  });
}

export function useDeleteCluster() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteCluster,
    onSuccess: () => client.invalidateQueries(),
  });
}

export function useTestSource() {
  return useMutation({ mutationFn: api.testSource });
}

export function useFolders(path: string | undefined) {
  return useQuery({
    queryKey: ["folders", path],
    queryFn: ({ signal }) => api.folders(path, signal),
    staleTime: 0,
  });
}
