import type { ReactNode } from "react";
import { type ComponentState, useSystemStatus } from "../hooks/useSystemStatus";
import { Panel } from "./Page";
import { StatusIndicator } from "./StatusIndicator";
import { locale, t } from "../i18n";
import { formatCores } from "../utils/format";

interface RowProps {
  name: string;
  state: ComponentState;
  children: ReactNode;
}

function Row({ name, state, children }: RowProps) {
  return (
    <div className="flex items-start justify-between gap-4 px-5 py-3">
      <div>
        <dt className="font-medium">{name}</dt>
        <dd className="text-sm text-muted tabular-nums">{children}</dd>
      </div>
      <dd className="shrink-0">
        <StatusIndicator state={state} />
      </dd>
    </div>
  );
}

export function SystemStatusPanel() {
  const { backend, database, schema, health, readiness, checkedAt } = useSystemStatus();
  const db = readiness?.database;
  const migrations = readiness?.migrations;
  return (
    <Panel title={t("System status")}>
      <dl className="divide-y divide-line">
        <Row name={t("Backend API")} state={backend}>
          {health
            ? t("Version {version}", { version: health.version })
            : backend === "down"
              ? t("No response")
              : t("Waiting")}
        </Row>
        <Row name={t("Database")} state={database}>
          {db?.status === "ok"
            ? t("PostgreSQL {server_version}, {latency_ms} ms", {
                server_version: db.server_version ?? "",
                latency_ms: formatCores(db.latency_ms ?? 0),
              })
            : database === "down"
              ? t("The backend cannot connect to PostgreSQL")
              : t("No information")}
        </Row>
        <Row name={t("Database schema")} state={schema}>
          {migrations?.status === "out_of_date"
            ? t("Revision {current}, expected {expected}", {
                current: migrations.current_revision ?? t("none"),
                expected: migrations.expected_revision ?? t("none"),
              })
            : migrations?.current_revision
              ? t("Revision {current_revision}", { current_revision: migrations.current_revision })
              : t("No information")}
        </Row>
      </dl>
      <p className="border-t border-line px-5 py-3 text-sm text-muted tabular-nums">
        {checkedAt > 0
          ? t("Last checked at {time}", { time: new Date(checkedAt).toLocaleTimeString(locale) })
          : t("First check in progress")}
      </p>
    </Panel>
  );
}
