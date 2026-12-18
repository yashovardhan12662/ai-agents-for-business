import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { Layout } from "@/components/Layout";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DisastersPage } from "@/pages/DisastersPage";
import { LiveMapPage } from "@/pages/LiveMapPage";
import { AffectedAreasPage } from "@/pages/AffectedAreasPage";
import { CampsPage } from "@/pages/CampsPage";
import { DemandForecastingPage } from "@/pages/DemandForecastingPage";
import { SuppliersPage } from "@/pages/SuppliersPage";
import { InventoryPage } from "@/pages/InventoryPage";
import { AllocationPage } from "@/pages/AllocationPage";
import { RoutesPage } from "@/pages/RoutesPage";
import { FleetPage } from "@/pages/FleetPage";
import { DeliveriesPage } from "@/pages/DeliveriesPage";
import { AgentsPage } from "@/pages/AgentsPage";
import { MCPExplorerPage } from "@/pages/MCPExplorerPage";
import { ApprovalsPage } from "@/pages/ApprovalsPage";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { SettingsPage } from "@/pages/SettingsPage";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { token } = useAuth();
  if (!token) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="disasters" element={<DisastersPage />} />
        <Route path="map" element={<LiveMapPage />} />
        <Route path="areas" element={<AffectedAreasPage />} />
        <Route path="camps" element={<CampsPage />} />
        <Route path="demand" element={<DemandForecastingPage />} />
        <Route path="suppliers" element={<SuppliersPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="allocation" element={<AllocationPage />} />
        <Route path="routes" element={<RoutesPage />} />
        <Route path="fleet" element={<FleetPage />} />
        <Route path="deliveries" element={<DeliveriesPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="mcp" element={<MCPExplorerPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
