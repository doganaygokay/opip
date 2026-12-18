import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { Route, Routes } from "react-router";
import { AppLayout } from "./layouts/AppLayout";
import { navigation } from "./layouts/navigation";
import { ClusterDetailsPage } from "./pages/ClusterDetailsPage";
import { EditClusterPage, NewClusterPage } from "./pages/ClusterFormPage";
import { ClusterManagementPage } from "./pages/ClusterManagementPage";
import { ClustersPage } from "./pages/ClustersPage";
import { ComparePage } from "./pages/ComparePage";
import { DataQualityPage } from "./pages/DataQualityPage";
import { EventsPage } from "./pages/EventsPage";
import { ForecastPage } from "./pages/ForecastPage";
import { ImportDataPage } from "./pages/ImportDataPage";
import { ImportHistoryPage } from "./pages/ImportHistoryPage";
import { ModelsPage } from "./pages/ModelsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OptimizationPage } from "./pages/OptimizationPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlannedPage } from "./pages/PlannedPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SyntheticDataPage } from "./pages/SyntheticDataPage";

const navItems = navigation.flatMap((section) => section.items);

export function App() {
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 10_000 } } }),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="/clusters" element={<ClustersPage />} />
          <Route path="/clusters/_compare" element={<ComparePage />} />
          <Route path="/clusters/:id" element={<ClusterDetailsPage />} />
          <Route path="/forecast" element={<ForecastPage />} />
          <Route path="/optimization" element={<OptimizationPage />} />
          <Route path="/models" element={<ModelsPage />} />
          <Route path="/events" element={<EventsPage />} />
          <Route path="/data/import" element={<ImportDataPage />} />
          <Route path="/data/history" element={<ImportHistoryPage />} />
          <Route path="/data/quality" element={<DataQualityPage />} />
          <Route path="/synthetic" element={<SyntheticDataPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/settings/clusters" element={<ClusterManagementPage />} />
          {/* Not a valid cluster identifier, so it cannot hide a cluster. */}
          <Route path="/settings/clusters/_new" element={<NewClusterPage />} />
          <Route path="/settings/clusters/:id" element={<EditClusterPage />} />
          {navItems.map(
            ({ label, path, planned }) =>
              planned && (
                <Route
                  key={path}
                  path={path}
                  element={<PlannedPage label={label} planned={planned} />}
                />
              ),
          )}
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </QueryClientProvider>
  );
}
