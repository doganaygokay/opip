import { type SubmitEvent, useState } from "react";
import { useSaveEvent } from "../hooks/useEvents";
import type { EventKind } from "../types/api";
import { EVENT_KINDS, type EventFormValues, formToEvent, IMPACTS, needsEnd } from "../utils/events";
import { ActionError, Button, Field } from "./ui";
import { t } from "../i18n";

interface EventFormProps {
  clusterId: string;
  /** Null: a new event. */
  id: number | null;
  initial: EventFormValues;
  onClose: () => void;
}

export function EventForm({ clusterId, id, initial, onClose }: EventFormProps) {
  const [form, setForm] = useState(initial);
  const [checked, setChecked] = useState(false);
  const save = useSaveEvent();
  const { errors, body } = formToEvent(clusterId, form);
  const error = (field: string) => (checked ? errors[field] : undefined);
  const change = (values: Partial<EventFormValues>) => {
    setForm((previous) => ({ ...previous, ...values }));
  };
  const { kind } = form;

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    setChecked(true);
    if (Object.keys(errors).length === 0) save.mutate({ id, body }, { onSuccess: onClose });
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 p-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field label={t("Name")} error={error("name")}>
          {(props) => (
            <input
              {...props}
              maxLength={120}
              value={form.name}
              onChange={(event) => {
                change({ name: event.target.value });
              }}
            />
          )}
        </Field>
        <Field label={t("Type")} hint={EVENT_KINDS[kind].description}>
          {(props) => (
            <select
              {...props}
              value={kind}
              onChange={(event) => {
                change({ kind: event.target.value as EventKind });
              }}
            >
              {Object.entries(EVENT_KINDS).map(([value, { label }]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label={t("Note")} hint={t("Optional.")}>
          {(props) => (
            <input
              {...props}
              maxLength={2000}
              value={form.description}
              onChange={(event) => {
                change({ description: event.target.value });
              }}
            />
          )}
        </Field>
        <Field label={t("Start")} error={error("starts")}>
          {(props) => (
            <input
              {...props}
              type="datetime-local"
              value={form.starts}
              onChange={(event) => {
                change({ starts: event.target.value });
              }}
            />
          )}
        </Field>
        {kind !== "step" && (
          <Field
            label={t("End")}
            error={error("ends")}
            hint={needsEnd(kind) ? undefined : t("Leave empty if it stays.")}
          >
            {(props) => (
              <input
                {...props}
                type="datetime-local"
                value={form.ends}
                onChange={(event) => {
                  change({ ends: event.target.value });
                }}
              />
            )}
          </Field>
        )}
        {kind === "seasonal" && (
          <Field label={t("Repeats after (days)")} error={error("repeat")}>
            {(props) => (
              <input
                {...props}
                inputMode="numeric"
                value={form.repeat}
                onChange={(event) => {
                  change({ repeat: event.target.value.trim() });
                }}
              />
            )}
          </Field>
        )}
      </div>
      {kind === "capacity" ? (
        <div className="max-w-xs">
          <Field
            label={t("Worker nodes")}
            error={error("nodes")}
            hint={t(
              "Added nodes, or a negative number. They count as large as today's average node.",
            )}
          >
            {(props) => (
              <input
                {...props}
                value={form.nodes}
                onChange={(event) => {
                  change({ nodes: event.target.value });
                }}
              />
            )}
          </Field>
        </div>
      ) : (
        <fieldset>
          <legend className="font-medium">
            {kind === "ramp" ? t("Expected change per day") : t("Expected change")}
          </legend>
          <p className="mt-1 max-w-3xl text-sm text-muted">
            {t(
              "Needed for events in the future; a metric without a number stays as it is. The effect of a past event is estimated from the measurements, and the number is used only if that is not possible yet. Negative numbers are decreases.",
            )}
          </p>
          <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {IMPACTS.map(({ metric, label }) => (
              <Field key={metric} label={label} error={error(metric)}>
                {(props) => (
                  <input
                    {...props}
                    value={form.impacts[metric] ?? ""}
                    onChange={(event) => {
                      change({ impacts: { ...form.impacts, [metric]: event.target.value } });
                    }}
                  />
                )}
              </Field>
            ))}
          </div>
        </fieldset>
      )}
      <label className="flex gap-2">
        <input
          type="checkbox"
          className="accent-observed"
          checked={form.hypothetical}
          onChange={(event) => {
            change({ hypothetical: event.target.checked });
          }}
        />
        {t("What-if only: not decided, so forecasts use it only when you select it")}
      </label>
      <div className="flex gap-3">
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {id === null ? t("Register event") : t("Save event")}
        </Button>
        <Button onClick={onClose}>{t("Cancel")}</Button>
      </div>
      <ActionError error={save.error} />
    </form>
  );
}
