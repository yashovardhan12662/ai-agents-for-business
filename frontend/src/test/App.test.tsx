import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "@/App";

describe("RESQGRID AI Frontend", () => {
  it("renders login portal with RBAC role switcher when unauthenticated", () => {
    localStorage.clear();
    render(<App />);
    expect(screen.getByText(/RESQGRID AI/i)).toBeInTheDocument();
    expect(screen.getByText(/Operator Sign In/i)).toBeInTheDocument();
    expect(screen.getByText(/Emergency Manager/i)).toBeInTheDocument();
    expect(screen.getByText(/Logistics Operator/i)).toBeInTheDocument();
  });

  it("renders authenticated command centre shell and navigation modules", async () => {
    localStorage.setItem("resqgrid_token", "test-jwt-token");
    localStorage.setItem(
      "resqgrid_user",
      JSON.stringify({
        id: "usr-1",
        email: "manager@resqgrid.ai",
        full_name: "Priya Reddy",
        role_name: "emergency_manager",
        organization: "GHMC Command",
        permissions: ["*"],
      })
    );
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          active_disasters: 1,
          critical_alerts: 1,
          total_affected_population: 48500,
          active_relief_camps: 3,
          available_resources_units: 12000,
          critical_supply_shortages: 6,
          available_suppliers: 5,
          active_delivery_vehicles: 10,
          completed_deliveries: 0,
          delayed_deliveries: 1,
          active_ai_agents: 7,
          pending_approvals: 2,
          simulation_mode: true,
          generated_at: new Date().toISOString(),
        }),
      })
    );

    window.history.pushState({}, "", "/");
    render(<App />);
    expect(await screen.findByText(/48,500/i)).toBeInTheDocument();
    expect(screen.getByText(/Command Centre Dashboard/i)).toBeInTheDocument();
    expect(screen.getByText(/MCP Tool Explorer/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Approval Centre/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Live Emergency Map/i)).toBeInTheDocument();
  });
});
