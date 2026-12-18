import { type SubmitEvent, useState } from "react";
import { Link } from "react-router";
import { useEvents } from "../hooks/useEvents";
import { useStartForecast } from "../hooks/useForecasts";
import { isActive, useJobs } from "../hooks/useJobs";
import type { BusinessEvent, Cluster, ModelChoice } from "../types/api";
import { EVENT_KINDS, periodText } from "../utils/events";
import { AUTOMATIC, MODELS } from "../utils/forecast";
import { horizonText } from "../utils/performance";
import { JobProgress } from "./JobList";
import { ActionError, Button, Field } from "./ui";
import { Rich } from "./Rich";
import { t } from "../i18n";

const HORIZONS = [1, 7, 14, 30, 60, 90];
const TRAINING = [14, 28, 60, 90, 180, 365];
const HOLDOUTS = [7, 14, 30, 60, 90];
const MAX_HORIZON = 180;
const MAX_HEADROOM = 90;

const isWholeBetween = (value: number, low: number, high: number) =>
  Number.isInteger(value) && value >= low && value <= high;

interface EventChoiceProps {
  events: BusinessEvent[];
  selected: (event: BusinessEvent) => boolean;
  onChange: (id: number, selected: boolean) => void;
}

function EventChoice({ events, selected, onChange }: EventChoiceProps) {
  return (
    <fieldset>
      <legend className="text-sm font-medium">{t("Business events")}</legend>
      <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto">
        {events.map((event) => (
          <li key={event.id}>
            <label className="flex gap-2">
              <input
                type="checkbox"
                className="accent-observed"
                checked={selected(event)}
                onChange={({ target }) => {
                  onChange(event.id, target.checked);
                }}
              />
              <span>
                {event.name}
                <span className="text-sm text-muted">
                  {" "}
                  {EVENT_KINDS[event.kind].label}, {periodText(event)}
                  {event.hypothetical && `, ${t("what-if")}`}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

interface ForecastFormProps {
  clusters: Cluster[];
  cluster: Cluster;
  onClusterChange: (id: string) => void;
  /** Called when a calculation was accepted. */
  onStart: () => void;
}

export function ForecastForm({ clusters, cluster, onClusterChange, onStart }: ForecastFormProps) {
  const [model, setModel] = useState<ModelChoice>("auto");
  const [horizon, setHorizon] = useState("30");
  const [custom, setCustom] = useState("45");
  const [training, setTraining] = useState("");
  const [headroom, setHeadroom] = useState("");
  const [holdout, setHoldout] = useState("0");
  // Only what differs from the default, which is every event that is decided.
  const [choices, setChoices] = useState<Partial<Record<number, boolean>>>({});
  const { data: events = [] } = useEvents(cluster.cluster_id);
  const selected = ({ id, hypothetical }: BusinessEvent) => choices[id] ?? !hypothetical;
  const start = useStartForecast();
  const { data: jobs } = useJobs();

  const own = jobs?.filter(
    ({ type, subject }) => type === "forecast" && subject === cluster.cluster_id,
  );
  const running = own?.filter(isActive) ?? [];
  const started = own?.find(({ id }) => id === start.data?.id);

  const days = Number(horizon === "custom" ? custom : horizon);
  const horizonError = isWholeBetween(days, 1, MAX_HORIZON)
    ? undefined
    : t("Enter whole days from 1 to {max}", {
        max: String(MAX_HORIZON),
      });
  const percent = headroom === "" ? null : Number(headroom);
  const headroomError =
    percent === null || isWholeBetween(percent, 0, MAX_HEADROOM)
      ? undefined
      : t("Enter a whole number from 0 to {max}", {
          max: String(MAX_HEADROOM),
        });

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    if (horizonError || headroomError) return;
    start.mutate(
      {
        cluster_id: cluster.cluster_id,
        model,
        horizon_days: days,
        training_days: training ? Number(training) : null,
        headroom_pct: percent,
        event_ids: events.length > 0 ? events.filter(selected).map(({ id }) => id) : null,
        holdout_days: Number(holdout),
      },
      { onSuccess: onStart },
    );
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 p-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field label={t("Cluster")}>
          {(props) => (
            <select
              {...props}
              value={cluster.cluster_id}
              onChange={(event) => {
                onClusterChange(event.target.value);
              }}
            >
              {clusters.map(({ cluster_id, display_name }) => (
                <option key={cluster_id} value={cluster_id}>
                  {display_name}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label={t("Model")} hint={(model === "auto" ? AUTOMATIC : MODELS[model]).description}>
          {(props) => (
            <select
              {...props}
              value={model}
              onChange={(event) => {
                setModel(event.target.value as ModelChoice);
              }}
            >
              <option value="auto">{AUTOMATIC.label}</option>
              {Object.entries(MODELS).map(([id, { label }]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label={t("Headroom (%)")}
          error={headroomError}
          hint={t("Share of every node to keep free.")}
        >
          {(props) => (
            <input
              {...props}
              inputMode="numeric"
              placeholder={t("{headroom_pct}, as set for the cluster", {
                headroom_pct: String(cluster.headroom_pct),
              })}
              value={headroom}
              onChange={(event) => {
                setHeadroom(event.target.value.trim());
              }}
            />
          )}
        </Field>
        <Field label={t("Forecast horizon")}>
          {(props) => (
            <select
              {...props}
              value={horizon}
              onChange={(event) => {
                setHorizon(event.target.value);
              }}
            >
              {HORIZONS.map((value) => (
                <option key={value} value={value}>
                  {horizonText(value)}
                </option>
              ))}
              <option value="custom">{t("Other")}</option>
            </select>
          )}
        </Field>
        {horizon === "custom" && (
          <Field label={t("Days ahead")} error={horizonError}>
            {(props) => (
              <input
                {...props}
                inputMode="numeric"
                value={custom}
                onChange={(event) => {
                  setCustom(event.target.value.trim());
                }}
              />
            )}
          </Field>
        )}
        <Field label={t("Learn from")}>
          {(props) => (
            <select
              {...props}
              value={training}
              onChange={(event) => {
                setTraining(event.target.value);
              }}
            >
              <option value="">{t("All stored history")}</option>
              {TRAINING.map((value) => (
                <option key={value} value={value}>
                  {t("Last {value} days", { value })}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label={t("Start the forecast")}
          hint={
            holdout === "0"
              ? undefined
              : t("Uses nothing measured after that day, then compares the forecast with it.")
          }
        >
          {(props) => (
            <select
              {...props}
              value={holdout}
              onChange={(event) => {
                setHoldout(event.target.value);
              }}
            >
              <option value="0">{t("At the newest data")}</option>
              {HOLDOUTS.map((value) => (
                <option key={value} value={value}>
                  {t("{value} days earlier, as a check", { value })}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      {events.length > 0 ? (
        <EventChoice
          events={events}
          selected={selected}
          onChange={(id, value) => {
            setChoices((previous) => ({ ...previous, [id]: value }));
          }}
        />
      ) : (
        <p className="text-sm text-muted">
          <Rich
            text={t(
              "No business events are registered. <a>Register one</a> to separate it from growth, or to see what a decision would change.",
            )}
          >
            {(marked) => (
              <Link to={`/events?cluster=${cluster.cluster_id}`} className="underline">
                {marked}
              </Link>
            )}
          </Rich>
        </p>
      )}
      <Button type="submit" variant="primary" disabled={start.isPending}>
        {t("Calculate forecast")}
      </Button>
      <ActionError error={start.error} />
      {started?.status === "failed" && (
        <ActionError error={new Error(started.error ?? t("The calculation failed."))} />
      )}
      {running.map((job) => (
        <JobProgress key={job.id} job={job} />
      ))}
    </form>
  );
}
