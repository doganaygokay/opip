import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { Route, Routes } from "react-router";
import { Allowed, AuthGate, Home } from "./components/Login";
import { AppLayout } from "./layouts/AppLayout";
import { navigation } from "./layouts/navigation";
import { AccessPage } from "./pages/AccessPage";
import { ClusterDetailsPage } from "./pages/ClusterDetailsPage";
import { EditClusterPage, NewClusterPage } from "./pages/ClusterFormPage";
import { ClusterManagementPage } from "./pages/ClusterManagementPage";
import { ClustersPage } from "./pages/ClustersPage";
import { ComparePage } from "./pages/ComparePage";
import { DataQualityPage } from "./pages/DataQualityPage";
import { EventsPage } from "./pages/EventsPage";
import { ForecastPage } from "./pages/ForecastPage";
import { GrowthPage } from "./pages/GrowthPage";
import { NetworkPage } from "./pages/NetworkPage";
import { ImportDataPage } from "./pages/ImportDataPage";
import { ImportHistoryPage } from "./pages/ImportHistoryPage";
import { ModelsPage } from "./pages/ModelsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OptimizationPage } from "./pages/OptimizationPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlannedPage } from "./pages/PlannedPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SyntheticDataPage } from "./pages/SyntheticDataPage";
import type { Permission } from "./types/api";

const navItems = navigation.flatMap((section) => section.items);

const allowed = (permission: Permission | undefined, page: ReactNode) => (
  <Allowed permission={permission}>{page}</Allowed>
);

export const newQueryClient = () =>
  new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 10_000 } },
  });

/** `client` is for tests, which may start signed in. */
export function App({ client }: { client?: QueryClient }) {
  const [queryClient] = useState(() => client ?? newQueryClient());
  return (
    <QueryClientProvider client={queryClient}>
      <AuthGate>
        <Routes>
          <Route element={<AppLayout />}>
            <Route
              index
              element={
                <Home>
                  <OverviewPage />
                </Home>
              }
            />
            <Route
              path="/clusters"
              element={allowed("capacity.view", <ClustersPage />)}
            />
            <Route
              path="/clusters/_compare"
              element={allowed("capacity.view", <ComparePage />)}
            />
            <Route
              path="/clusters/:id"
              element={allowed("capacity.view", <ClusterDetailsPage />)}
            />
            <Route
              path="/forecast"
              element={allowed("forecasts.view", <ForecastPage />)}
            />
            <Route
              path="/growth"
              element={allowed("growth.view", <GrowthPage />)}
            />
            <Route
              path="/optimization"
              element={allowed("optimization.view", <OptimizationPage />)}
            />
            <Route
              path="/models"
              element={allowed("models.view", <ModelsPage />)}
            />
            <Route
              path="/events"
              element={allowed("events.view", <EventsPage />)}
            />
            <Route
              path="/data/import"
              element={allowed("data.import", <ImportDataPage />)}
            />
            <Route
              path="/data/history"
              element={allowed("data.view", <ImportHistoryPage />)}
            />
            <Route
              path="/data/quality"
              element={allowed("data.view", <DataQualityPage />)}
            />
            <Route
              path="/synthetic"
              element={allowed("synthetic.manage", <SyntheticDataPage />)}
            />
            <Route path="/settings" element={<SettingsPage />} />
            <Route
              path="/settings/network"
              element={allowed("capacity.view", <NetworkPage />)}
            />
            <Route
              path="/settings/clusters"
              element={allowed("clusters.manage", <ClusterManagementPage />)}
            />
            {/* Not a valid cluster identifier, so it cannot hide a cluster. */}
            <Route
              path="/settings/clusters/_new"
              element={allowed("clusters.manage", <NewClusterPage />)}
            />
            <Route
              path="/settings/clusters/:id"
              element={allowed("clusters.manage", <EditClusterPage />)}
            />
            <Route
              path="/settings/access"
              element={allowed("access.manage", <AccessPage />)}
            />
            {navItems.map(
              ({ label, path, planned, permission }) =>
                planned && (
                  <Route
                    key={path}
                    path={path}
                    element={allowed(
                      permission,
                      <PlannedPage label={label} planned={planned} />,
                    )}
                  />
                ),
            )}
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AuthGate>
    </QueryClientProvider>
  );
}
