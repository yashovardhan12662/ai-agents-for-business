# RESQGRID MCP SERVER — Setup & Integration Guide

`RESQGRID MCP SERVER` is implemented using the official **Model Context Protocol Python SDK (`mcp` 2.x, `MCPServer`)** and supports both **Streamable HTTP** and **Stdio** transports.

## 1. Transports

### A. Embedded Streamable HTTP (FastAPI Mount)
When running the FastAPI backend (`uvicorn app.main:app --port 8000`), the MCP server is mounted automatically at:
- `http://localhost:8000/mcp`

### B. Standalone Streamable HTTP Server
```bash
cd resqgrid-ai/backend
.venv/Scripts/python -m app.mcp.server --transport streamable-http --host 127.0.0.1 --port 8001
```

### C. Local Stdio Transport
```bash
cd resqgrid-ai/backend
.venv/Scripts/python -m app.mcp.server --transport stdio
```

Example MCP client JSON configuration:
```json
{
  "mcpServers": {
    "resqgrid": {
      "command": "python",
      "args": ["-m", "app.mcp.server", "--transport", "stdio"],
      "cwd": "./resqgrid-ai/backend"
    }
  }
}
```

---

## 2. Authentication & Tool-Level RBAC

- **Bearer Verification**: `ResqGridTokenVerifier` accepts either a valid RESQGRID user JWT or the configured service token (`MCP_AUTH_TOKEN`).
- **Role Permission Enforcement**: `ResqGridAuditMiddleware` (`ServerMiddleware`) validates every `tools/call` against `MCP_TOOL_PERMISSIONS`, enforces sliding-window rate limits, and writes every execution (success, error, or denied) to `mcp_tool_logs`.
- **Approval Safeguard**: `execute_approved_order` verifies an existing `Approval` record with `status == "approved"` before reserving stock or dispatching vehicles.

---

## 3. Exposed Primitives

### 28 MCP Tools (Domains A–J)
- **A. Disaster Intelligence**: `get_disaster_status`, `register_disaster`, `get_affected_areas`, `assess_disaster_risk`
- **B. Weather Monitoring**: `get_weather_alerts`, `get_weather_forecast`
- **C. Demand Forecasting**: `calculate_resource_demand`, `forecast_future_demand`
- **D. Supplier Discovery**: `find_suppliers`, `compare_suppliers`, `get_supplier_details`
- **E. Inventory Management**: `check_inventory`, `reserve_inventory`, `update_inventory`
- **F. Resource Optimization**: `optimize_resource_allocation`, `optimize_vehicle_assignment`, `simulate_relief_scenario`
- **G. Route Optimization**: `find_safe_routes`, `recalculate_route`
- **H. Fleet Tracking**: `get_vehicle_locations`, `update_vehicle_status`, `assign_vehicle`
- **I. Order Management**: `create_relief_order`, `request_order_approval`, `execute_approved_order`
- **J. Delivery Monitoring**: `track_delivery`, `report_delivery_incident`, `confirm_delivery`

### 7 Read-Only MCP Resources
- `resqgrid://disasters/active`
- `resqgrid://weather/alerts`
- `resqgrid://suppliers/available` (masks sensitive contact info for non-operator roles)
- `resqgrid://inventory/summary`
- `resqgrid://fleet/locations`
- `resqgrid://deliveries/active`
- `resqgrid://operations/summary`

### 6 Reusable MCP Prompts
`emergency_assessment`, `supply_shortage_analysis`, `resource_allocation_planning`, `delivery_route_analysis`, `emergency_operations_report`, `disaster_response_simulation`.
