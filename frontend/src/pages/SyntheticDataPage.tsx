import { useState } from "react";
import { DatasetList } from "../components/DatasetList";
import { JobList } from "../components/JobList";
import { Page, Panel } from "../components/Page";
import { QueryView } from "../components/QueryState";
import { SyntheticEditor } from "../components/SyntheticEditor";
import { SyntheticBadge } from "../components/ui";
import { usePresets } from "../hooks/useData";
import type { SyntheticParams } from "../types/api";
import { t } from "../i18n";

export function SyntheticDataPage() {
  const presets = usePresets();
  // Settings of an earlier dataset. The key makes the form start again from them.
  const [reused, setReused] = useState<{ key: string; params: SyntheticParams }>();
  return (
    <Page
      title={t("Synthetic data")}
      description={t(
        "Generate realistic metric history to test OPIP against a known answer. Synthetic data is always labeled and never mixed with real data.",
      )}
      actions={<SyntheticBadge />}
    >
      <div className="space-y-6">
        <QueryView query={presets} label={t("Loading scenarios")}>
          {(data) => (
            <SyntheticEditor key={reused?.key} presets={data} initial={reused?.params ?? null} />
          )}
        </QueryView>
        <JobList
          types={["generate", "delete_dataset"]}
          empty={t("Generator runs appear here with their progress.")}
        />
        <Panel title={t("Synthetic datasets")}>
          <DatasetList
            onReuse={(dataset) => {
              setReused({
                key: `${dataset.uid}-${String(Date.now())}`,
                params: dataset.parameters,
              });
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          />
        </Panel>
      </div>
    </Page>
  );
}
