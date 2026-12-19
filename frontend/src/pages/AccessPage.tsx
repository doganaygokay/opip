import { useState } from "react";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  ConfirmDialog,
  Field,
  RowHeader,
  Table,
} from "../components/ui";
import {
  useAudit,
  useDeleteRole,
  useEndSessions,
  usePermissionGroups,
  useRoles,
  useSaveRole,
  useUsers,
} from "../hooks/useAccess";
import { useClusters } from "../hooks/useClusters";
import type { Permission, PermissionGroup, Role } from "../types/api";
import {
  AREA_LABELS,
  AUDIT_LABELS,
  NEW_ROLE,
  PERMISSION_LABELS,
  type RoleForm,
  roleForm,
  roleInput,
  scopeText,
} from "../utils/access";
import { formatTime } from "../utils/format";
import { plural, t } from "../i18n";

type Tab = "roles" | "users" | "audit";

function RoleEditor({
  role,
  groups,
  onDone,
}: {
  role: Role | null;
  groups: PermissionGroup[];
  onDone: () => void;
}) {
  const save = useSaveRole();
  const clusters = useClusters();
  const [form, setForm] = useState<RoleForm>(role ? roleForm(role) : NEW_ROLE);
  const fixed = role?.built_in ?? false;
  const set = (change: Partial<RoleForm>) => {
    setForm({ ...form, ...change });
  };
  const toggle = (permission: Permission, on: boolean) => {
    set({
      permissions: on
        ? [...form.permissions, permission]
        : form.permissions.filter((item) => item !== permission),
    });
  };
  return (
    <form
      aria-label={
        role ? t("Edit role {name}", { name: role.name }) : t("New role")
      }
      className="space-y-6 p-5"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(
          { id: role?.id ?? null, body: roleInput(form) },
          { onSuccess: onDone },
        );
      }}
    >
      {fixed && (
        <p className="text-sm text-muted">
          {t(
            "The administrator role always has every permission on all data. Only the groups that receive it can change.",
          )}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("Name")}>
          {(props) => (
            <input
              {...props}
              required
              disabled={fixed}
              value={form.name}
              onChange={(event) => {
                set({ name: event.target.value });
              }}
            />
          )}
        </Field>
        <Field label={t("Description")}>
          {(props) => (
            <input
              {...props}
              disabled={fixed}
              value={form.description}
              onChange={(event) => {
                set({ description: event.target.value });
              }}
            />
          )}
        </Field>
      </div>

      {!fixed && (
        <fieldset>
          <legend className="font-semibold">{t("Permissions")}</legend>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            {groups.map(({ area, permissions }) => (
              <fieldset key={area} className="rounded border border-line p-3">
                <legend className="px-1 text-sm font-medium">
                  {AREA_LABELS[area] ?? area}
                </legend>
                {permissions.map((permission) => (
                  <label key={permission} className="mt-2 flex gap-2 text-sm">
                    <input
                      type="checkbox"
                      className="mt-1 accent-observed"
                      checked={form.permissions.includes(permission)}
                      onChange={(event) => {
                        toggle(permission, event.target.checked);
                      }}
                    />
                    <span>
                      <span className="font-medium">
                        {PERMISSION_LABELS[permission].label}
                      </span>
                      <span className="block text-muted">
                        {PERMISSION_LABELS[permission].hint}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
        </fieldset>
      )}

      {!fixed && (
        <fieldset>
          <legend className="font-semibold">{t("Data the role covers")}</legend>
          <div className="mt-3 flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="clusters"
                className="accent-observed"
                checked={form.allClusters}
                onChange={() => {
                  set({ allClusters: true });
                }}
              />
              {t("All clusters, also those added later")}
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="clusters"
                className="accent-observed"
                checked={!form.allClusters}
                onChange={() => {
                  set({ allClusters: false });
                }}
              />
              {t("Only these clusters")}
            </label>
          </div>
          {!form.allClusters && (
            <QueryView query={clusters} label={t("Loading clusters")}>
              {({ items }) => (
                <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 text-sm">
                  {items.map((cluster) => (
                    <label
                      key={cluster.cluster_id}
                      className="flex items-center gap-2"
                    >
                      <input
                        type="checkbox"
                        className="accent-observed"
                        checked={form.clusters.includes(cluster.cluster_id)}
                        onChange={(event) => {
                          set({
                            clusters: event.target.checked
                              ? [...form.clusters, cluster.cluster_id]
                              : form.clusters.filter(
                                  (item) => item !== cluster.cluster_id,
                                ),
                          });
                        }}
                      />
                      {cluster.display_name}
                    </label>
                  ))}
                </div>
              )}
            </QueryView>
          )}
          <div className="mt-4 max-w-xl">
            <Field
              label={t("Namespaces")}
              hint={t(
                "Empty: all namespaces. Otherwise one per line; * stands for any text, e.g. shop-* for the namespaces of one application. Only with View recommendations alone.",
              )}
            >
              {(props) => (
                <textarea
                  {...props}
                  rows={3}
                  value={form.namespaces}
                  onChange={(event) => {
                    set({ namespaces: event.target.value });
                  }}
                />
              )}
            </Field>
          </div>
        </fieldset>
      )}

      <div className="max-w-xl">
        <Field
          label={t("Directory groups")}
          hint={t(
            "One group per line, by its name (CN) or full DN, e.g. G_OPIP_Admins. Members get this role at their next sign-in.",
          )}
        >
          {(props) => (
            <textarea
              {...props}
              rows={4}
              value={form.groups}
              onChange={(event) => {
                set({ groups: event.target.value });
              }}
            />
          )}
        </Field>
      </div>

      <ActionError error={save.error} />
      <div className="flex gap-3">
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {t("Save role")}
        </Button>
        <Button onClick={onDone}>{t("Cancel")}</Button>
      </div>
    </form>
  );
}

const ROLE_COLUMNS = [
  t("Role"),
  t("Directory groups"),
  t("Permissions"),
  t("Data"),
  t("Actions"),
];

function Roles() {
  const roles = useRoles();
  const groups = usePermissionGroups();
  const remove = useDeleteRole();
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const [deleting, setDeleting] = useState<Role>();

  if (editing !== null && groups.data) {
    return (
      <Panel title={editing === "new" ? t("New role") : editing.name}>
        <RoleEditor
          role={editing === "new" ? null : editing}
          groups={groups.data}
          onDone={() => {
            setEditing(null);
          }}
        />
      </Panel>
    );
  }
  return (
    <Panel title={t("Roles")}>
      <div className="flex items-center justify-between gap-4 p-5">
        <p className="max-w-2xl text-sm text-muted">
          {t(
            "A role is a set of permissions on some data. Members of its directory groups receive it; someone in several groups gets all of their roles.",
          )}
        </p>
        <Button
          variant="primary"
          onClick={() => {
            setEditing("new");
          }}
        >
          {t("Add a role")}
        </Button>
      </div>
      <QueryView query={roles} label={t("Loading roles")}>
        {(items) => (
          <Table label={t("Roles")} columns={ROLE_COLUMNS}>
            {items.map((role) => (
              <tr key={role.id}>
                <RowHeader>
                  {role.name}
                  {role.description && (
                    <p className="font-normal text-muted">{role.description}</p>
                  )}
                </RowHeader>
                <td className="break-all">
                  {role.groups.length > 0
                    ? role.groups.join(", ")
                    : t("No group yet")}
                </td>
                <td>
                  {role.built_in
                    ? t("All")
                    : role.permissions
                        .map((item) => PERMISSION_LABELS[item].label)
                        .join(", ") || t("None")}
                </td>
                <td>
                  {role.built_in
                    ? t("All data")
                    : scopeText(role.clusters, role.namespaces)}
                </td>
                <td>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      aria-label={t("Edit role {name}", { name: role.name })}
                      onClick={() => {
                        setEditing(role);
                      }}
                    >
                      {t("Edit")}
                    </Button>
                    {!role.built_in && (
                      <Button
                        variant="danger"
                        aria-label={t("Delete role {name}", {
                          name: role.name,
                        })}
                        onClick={() => {
                          setDeleting(role);
                        }}
                      >
                        {t("Delete")}
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </QueryView>
      {remove.error && (
        <div className="border-t border-line p-5">
          <ActionError error={remove.error} />
        </div>
      )}
      {deleting && (
        <ConfirmDialog
          title={t("Delete role {name}?", { name: deleting.name })}
          action={t("Delete role")}
          onConfirm={() => {
            remove.mutate(deleting.id);
          }}
          onClose={() => {
            setDeleting(undefined);
          }}
        >
          {t("Its groups lose these permissions at their next request.")}
        </ConfirmDialog>
      )}
    </Panel>
  );
}

const USER_COLUMNS = [
  t("User"),
  t("Directory groups"),
  t("Roles"),
  t("Last sign-in"),
  t("Actions"),
];

function Users() {
  const users = useUsers();
  const end = useEndSessions();
  return (
    <Panel title={t("Users")}>
      <p className="max-w-2xl p-5 text-sm text-muted">
        {t(
          "Everyone who signed in, with the groups the directory gave at their last sign-in. Group changes in the directory count from the next sign-in.",
        )}
      </p>
      <QueryView query={users} label={t("Loading users")}>
        {(items) =>
          items.length === 0 ? (
            <EmptyState title={t("Nobody signed in yet")}>
              {t("Users appear here after their first sign-in.")}
            </EmptyState>
          ) : (
            <Table label={t("Users")} columns={USER_COLUMNS}>
              {items.map((user) => (
                <tr key={user.username}>
                  <RowHeader>
                    {user.display_name ?? user.username}
                    <p className="font-normal text-muted">{user.username}</p>
                  </RowHeader>
                  <td className="max-w-sm break-words">
                    {user.groups.length > 0
                      ? user.groups.join(", ")
                      : t("None")}
                  </td>
                  <td>
                    {user.roles.length > 0
                      ? user.roles.join(", ")
                      : t("No role")}
                  </td>
                  <td className="whitespace-nowrap">
                    {formatTime(user.last_login_at)}
                  </td>
                  <td>
                    {user.open_sessions > 0 && (
                      <Button
                        disabled={end.isPending}
                        aria-label={t("Sign out {name} everywhere", {
                          name: user.username,
                        })}
                        onClick={() => {
                          end.mutate(user.username);
                        }}
                      >
                        {plural(
                          user.open_sessions,
                          "End {count} session",
                          "End {count} sessions",
                        )}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )
        }
      </QueryView>
      <ActionError error={end.error} />
    </Panel>
  );
}

const AUDIT_COLUMNS = [t("Time"), t("User"), t("Event"), t("Details")];

function Audit() {
  const [offset, setOffset] = useState(0);
  const audit = useAudit(offset);
  return (
    <Panel title={t("Audit log")}>
      <QueryView query={audit} label={t("Loading the audit log")}>
        {({ items, total, limit }) => (
          <>
            <Table label={t("Audit log")} columns={AUDIT_COLUMNS}>
              {items.map((event) => (
                <tr key={event.id}>
                  <td className="whitespace-nowrap">{formatTime(event.at)}</td>
                  <td>{event.username ?? ""}</td>
                  <td>{AUDIT_LABELS[event.action] ?? event.action}</td>
                  <td className="break-all text-muted">
                    {Object.keys(event.detail).length > 0
                      ? JSON.stringify(event.detail)
                      : ""}
                  </td>
                </tr>
              ))}
            </Table>
            <div className="flex items-center justify-between gap-3 p-5 text-sm text-muted">
              <span>{plural(total, "{count} event", "{count} events")}</span>
              <div className="flex gap-2">
                <Button
                  disabled={offset === 0}
                  onClick={() => {
                    setOffset(Math.max(0, offset - limit));
                  }}
                >
                  {t("Newer")}
                </Button>
                <Button
                  disabled={offset + limit >= total}
                  onClick={() => {
                    setOffset(offset + limit);
                  }}
                >
                  {t("Older")}
                </Button>
              </div>
            </div>
          </>
        )}
      </QueryView>
    </Panel>
  );
}

const TABS: [Tab, string][] = [
  ["roles", t("Roles")],
  ["users", t("Users")],
  ["audit", t("Audit log")],
];

export function AccessPage() {
  const [tab, setTab] = useState<Tab>("roles");
  return (
    <Page
      title={t("Access control")}
      description={t(
        "Who may see and change what. Users sign in with the company directory; roles are given to directory groups.",
      )}
    >
      <div
        role="tablist"
        aria-label={t("Access control")}
        className="mb-4 flex gap-2"
      >
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => {
              setTab(key);
            }}
            className={`rounded px-3 py-1.5 text-sm font-medium ${
              tab === key
                ? "bg-ink text-surface"
                : "text-muted hover:bg-canvas hover:text-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "roles" && <Roles />}
      {tab === "users" && <Users />}
      {tab === "audit" && <Audit />}
    </Page>
  );
}
