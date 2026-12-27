import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, SIGNED_OUT } from "../services/api";
import type { Me, Permission, RoleInput } from "../types/api";

const ME = ["me"];

/** The signed-in user. Fails with status 401 while nobody is signed in. */
export function useMe() {
  const client = useQueryClient();
  useEffect(() => {
    const signedOut = () => {
      void client.invalidateQueries({ queryKey: ME });
    };
    window.addEventListener(SIGNED_OUT, signedOut);
    return () => {
      window.removeEventListener(SIGNED_OUT, signedOut);
    };
  }, [client]);
  return useQuery({
    queryKey: ME,
    queryFn: ({ signal }) => api.me(signal),
    staleTime: 60_000,
  });
}

/** Public facts for the login page: the organisation's name and whether it has a logo. */
export function useLoginState() {
  return useQuery({
    queryKey: ["login-state"],
    queryFn: ({ signal }) => api.loginState(signal),
    staleTime: Infinity,
    retry: false,
  });
}

/** Whether the signed-in user holds a permission. Pages and buttons use it to hide what fails. */
export function useCan(): (permission: Permission) => boolean {
  const { data } = useQuery({
    queryKey: ME,
    queryFn: ({ signal }) => api.me(signal),
    staleTime: 60_000,
  });
  return (permission) => canDo(data, permission);
}

export function canDo(me: Me | undefined, permission: Permission): boolean {
  return me?.permissions[permission] !== undefined;
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.login,
    onSuccess: (me) => {
      // Drop what the previous user saw, but keep the query the gate watches.
      client.removeQueries({
        predicate: (query) => query.queryKey[0] !== ME[0],
      });
      client.setQueryData(ME, me);
    },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      client.removeQueries({
        predicate: (query) => query.queryKey[0] !== ME[0],
      });
      void client.invalidateQueries({ queryKey: ME });
    },
  });
}

export function usePermissionGroups() {
  return useQuery({
    queryKey: ["access", "permissions"],
    queryFn: ({ signal }) => api.permissionGroups(signal),
    staleTime: Infinity,
  });
}

export function useRoles() {
  return useQuery({
    queryKey: ["access", "roles"],
    queryFn: ({ signal }) => api.roles(signal),
  });
}

export function useSaveRole() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number | null; body: RoleInput }) => api.saveRole(input),
    onSuccess: () => client.invalidateQueries({ queryKey: ["access"] }),
  });
}

export function useDeleteRole() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteRole,
    onSuccess: () => client.invalidateQueries({ queryKey: ["access"] }),
  });
}

export function useUsers() {
  return useQuery({
    queryKey: ["access", "users"],
    queryFn: ({ signal }) => api.users(signal),
  });
}

export function useEndSessions() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.endSessions,
    onSuccess: () => client.invalidateQueries({ queryKey: ["access"] }),
  });
}

export function useAudit(offset: number) {
  return useQuery({
    queryKey: ["access", "audit", offset],
    queryFn: ({ signal }) => api.audit(offset, signal),
  });
}
