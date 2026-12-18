import { Page, Panel } from "../components/Page";
import { PlannedNotice } from "../components/PlannedNotice";
import type { NavItem } from "../layouts/navigation";
import { t } from "../i18n";

interface PlannedPageProps {
  label: string;
  planned: NonNullable<NavItem["planned"]>;
}

export function PlannedPage({ label, planned }: PlannedPageProps) {
  return (
    <Page title={label} description={planned.purpose}>
      <div className="space-y-6">
        <PlannedNotice phase={planned.phase}>{t("This page is not built yet.")}</PlannedNotice>
        <Panel title={t("What it will include")}>
          <ul className="list-disc space-y-1.5 py-4 pr-5 pl-10 marker:text-muted">
            {planned.features.map((feature) => (
              <li key={feature}>{feature}</li>
            ))}
          </ul>
        </Panel>
      </div>
    </Page>
  );
}
