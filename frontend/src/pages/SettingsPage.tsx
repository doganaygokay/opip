import { Link } from "react-router";
import { Page, Panel } from "../components/Page";
import { useSystemStatus } from "../hooks/useSystemStatus";
import { setTheme, THEMES, useTheme } from "../hooks/useTheme";
import { Rich } from "../components/Rich";
import { t } from "../i18n";

const THEME_LABELS = { light: t("Light"), dark: t("Dark"), system: t("Match system") };

export function SettingsPage() {
  const { theme } = useTheme();
  const { health, readiness } = useSystemStatus();
  const about = [
    [t("Version"), health?.version],
    [t("Environment"), health?.environment],
    ["PostgreSQL", readiness?.database.server_version],
    [t("Schema revision"), readiness?.migrations.current_revision],
  ] as const;

  return (
    <Page
      title={t("Settings")}
      description={t("Preferences for this browser and details of this installation.")}
    >
      <div className="space-y-6">
        <Panel title={t("Appearance")}>
          <fieldset className="p-5">
            <legend className="sr-only">{t("Theme")}</legend>
            <div className="flex flex-wrap gap-x-6 gap-y-3">
              {THEMES.map((option) => (
                <label key={option} className="flex cursor-pointer items-center gap-2">
                  <input
                    type="radio"
                    name="theme"
                    className="accent-observed"
                    checked={theme === option}
                    onChange={() => {
                      setTheme(option);
                    }}
                  />
                  {THEME_LABELS[option]}
                </label>
              ))}
            </div>
          </fieldset>
        </Panel>
        <Panel title={t("This installation")}>
          <dl className="grid gap-4 p-5 sm:grid-cols-4">
            {about.map(([name, value]) => (
              <div key={name}>
                <dt className="text-sm text-muted">{name}</dt>
                <dd className="font-medium tabular-nums">{value ?? t("Unavailable")}</dd>
              </div>
            ))}
          </dl>
        </Panel>
        <Panel title={t("EgressIP pools")}>
          <p className="p-5">
            <Rich
              text={t(
                "Egress networks, ranges and reservations of each cluster, and when they run out: <a>EgressIP pools</a>.",
              )}
            >
              {(marked) => (
                <Link to="/settings/network" className="text-observed underline underline-offset-4">
                  {marked}
                </Link>
              )}
            </Rich>
          </p>
        </Panel>
        <Panel title={t("Data sources and thresholds")}>
          <p className="p-5">
            <Rich
              text={t(
                "Every cluster has its own data folder, import schedule and warning thresholds. Change them in <a>cluster management</a>.",
              )}
            >
              {(marked) => (
                <Link
                  to="/settings/clusters"
                  className="text-observed underline underline-offset-4"
                >
                  {marked}
                </Link>
              )}
            </Rich>
          </p>
        </Panel>
      </div>
    </Page>
  );
}
