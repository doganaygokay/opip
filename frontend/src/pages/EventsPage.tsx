import { type ReactNode, useRef, useState } from "react";
import { EventForm } from "../components/EventForm";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  ConfirmDialog,
  RowHeader,
  SyntheticBadge,
  Table,
} from "../components/ui";
import { WithCluster } from "../components/WithCluster";
import { useDeleteEvent, useEvents, useEventSuggestions } from "../hooks/useEvents";
import type { BusinessEvent, Cluster } from "../types/api";
import {
  EVENT_KINDS,
  type EventFormValues,
  eventToForm,
  impactText,
  NEW_EVENT,
  periodText,
  suggestionToForm,
} from "../utils/events";
import { t } from "../i18n";

interface Editing {
  /** Null: a new event. */
  id: number | null;
  initial: EventFormValues;
  /** A new value opens a new form. */
  key: number;
}

function EventTable({
  events,
  onEdit,
}: {
  events: BusinessEvent[];
  onEdit: (event: BusinessEvent) => void;
}) {
  const remove = useDeleteEvent();
  const [doomed, setDoomed] = useState<BusinessEvent>();
  return (
    <>
      <Table
        label={t("Events")}
        columns={[t("Event"), t("Type"), t("Period"), t("Expected change"), t("Actions")]}
      >
        {events.map((event) => (
          <tr key={event.id} className="align-top">
            <RowHeader>
              {event.name}
              {event.hypothetical && <p className="font-normal text-muted">{t("What-if only")}</p>}
              {event.description && <p className="font-normal text-muted">{event.description}</p>}
            </RowHeader>
            <td>{EVENT_KINDS[event.kind].label}</td>
            <td className="tabular-nums">{periodText(event)}</td>
            <td className="tabular-nums">
              {impactText(event.impacts, event.kind, t("Not stated"))}
            </td>
            <td>
              <div className="flex gap-2">
                <Button
                  aria-label={t("Edit {name}", { name: event.name })}
                  onClick={() => {
                    onEdit(event);
                  }}
                >
                  {t("Edit")}
                </Button>
                <Button
                  aria-label={t("Delete {name}", { name: event.name })}
                  disabled={remove.isPending}
                  onClick={() => {
                    setDoomed(event);
                  }}
                >
                  {t("Delete")}
                </Button>
              </div>
            </td>
          </tr>
        ))}
      </Table>
      {remove.error && (
        <div className="px-5 py-3">
          <ActionError error={remove.error} />
        </div>
      )}
      {doomed && (
        <ConfirmDialog
          title={t("Delete {name}?", { name: doomed.name })}
          action={t("Delete event")}
          onConfirm={() => {
            remove.mutate(doomed.id);
          }}
          onClose={() => {
            setDoomed(undefined);
          }}
        >
          {t("Measurements and stored forecasts stay. New forecasts no longer know about it.")}
        </ConfirmDialog>
      )}
    </>
  );
}

function Suggestions({
  clusterId,
  onUse,
}: {
  clusterId: string;
  onUse: (form: EventFormValues) => void;
}) {
  const query = useEventSuggestions(clusterId);
  return (
    <Panel title={t("Unusual days without an event")}>
      <QueryView query={query} label={t("Searching for unusual days")}>
        {(found) =>
          found.length === 0 ? (
            <EmptyState title={t("Nothing stands out")}>
              {t(
                "Every larger change of level and every peak belongs to a registered event, or there is less than two weeks of history.",
              )}
            </EmptyState>
          ) : (
            <>
              <p className="max-w-3xl px-5 pt-4 text-sm text-muted">
                {t(
                  "Found by comparing days with the weeks around them. Register the ones you can explain. Nothing is corrected by itself, and ordinary changes can appear here too.",
                )}
              </p>
              <Table
                label={t("Unusual days")}
                columns={[t("Period"), t("Looks like"), t("Change"), t("Actions")]}
              >
                {found.map((item) => (
                  <tr
                    key={`${item.kind} ${item.starts_at} ${Object.keys(item.changes).join()}`}
                    className="align-top tabular-nums"
                  >
                    <RowHeader>{periodText(item)}</RowHeader>
                    <td>{EVENT_KINDS[item.kind].label}</td>
                    <td>{impactText(item.changes, item.kind, "")}</td>
                    <td>
                      <Button
                        aria-label={t("Register the change {item}", { item: periodText(item) })}
                        onClick={() => {
                          onUse(suggestionToForm(item));
                        }}
                      >
                        {t("Register")}
                      </Button>
                    </td>
                  </tr>
                ))}
              </Table>
            </>
          )
        }
      </QueryView>
    </Panel>
  );
}

function Events({ cluster, picker }: { cluster: Cluster; picker: ReactNode }) {
  const query = useEvents(cluster.cluster_id);
  const [editing, setEditing] = useState<Editing>();
  const top = useRef<HTMLDivElement>(null);
  const open = (id: number | null, initial: EventFormValues) => {
    setEditing((previous) => ({ id, initial, key: (previous?.key ?? 0) + 1 }));
    top.current?.scrollIntoView({ behavior: "smooth" });
  };
  return (
    <div ref={top} className="scroll-mt-20 space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        {picker}
        <Button
          variant="primary"
          onClick={() => {
            open(null, NEW_EVENT);
          }}
        >
          {t("New event")}
        </Button>
        {cluster.active_dataset?.kind === "synthetic" && (
          <span className="pb-2">
            <SyntheticBadge />
          </span>
        )}
      </div>
      {editing && (
        <Panel title={editing.id === null ? t("New event") : t("Edit event")}>
          <EventForm
            key={editing.key}
            clusterId={cluster.cluster_id}
            id={editing.id}
            initial={editing.initial}
            onClose={() => {
              setEditing(undefined);
            }}
          />
        </Panel>
      )}
      <Panel title={t("Registered events")}>
        <QueryView query={query} label={t("Loading events")}>
          {(events) =>
            events.length === 0 ? (
              <EmptyState title={t("No events yet")}>
                {t(
                  "Register decisions that changed demand, or will change it. Forecasts then separate them from growth.",
                )}
              </EmptyState>
            ) : (
              <EventTable
                events={events}
                onEdit={(event) => {
                  open(event.id, eventToForm(event));
                }}
              />
            )
          }
        </QueryView>
      </Panel>
      <Suggestions
        clusterId={cluster.cluster_id}
        onUse={(form) => {
          open(null, form);
        }}
      />
    </div>
  );
}

export function EventsPage() {
  return (
    <Page
      title={t("Business events")}
      description={t(
        "Decisions that change demand or capacity, so that forecasts do not mistake them for growth. Events belong to the data that a cluster shows.",
      )}
    >
      <WithCluster purpose={t("An event explains stored measurements.")}>
        {(cluster, picker) => <Events key={cluster.cluster_id} cluster={cluster} picker={picker} />}
      </WithCluster>
    </Page>
  );
}
