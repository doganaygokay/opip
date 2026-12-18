import { Page, Panel } from "../components/Page";
import { QualitySummary } from "../components/Quality";
import { EmptyState, QueryView } from "../components/QueryState";
import { useQuality } from "../hooks/useData";
import { t } from "../i18n";

export function DataQualityPage() {
  const quality = useQuality();
  return (
    <Page
      title={t("Data quality")}
      description={t(
        "How complete the stored data is. Missing measurements are never counted as zero.",
      )}
    >
      <div className="space-y-6">
        <QueryView query={quality} label={t("Loading data quality")}>
          {(clusters) =>
            clusters.length === 0 ? (
              <Panel>
                <EmptyState title={t("No clusters yet")}>
                  {t("Add a cluster or generate synthetic data first.")}
                </EmptyState>
              </Panel>
            ) : (
              clusters.map((item) => (
                <QualitySummary key={item.cluster_id} quality={item} title={item.display_name} />
              ))
            )
          }
        </QueryView>
      </div>
    </Page>
  );
}
