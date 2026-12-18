# RESQGRID AI — REST & WebSocket API Documentation

Base URL: `http://localhost:8000/api/v1` (Interactive OpenAPI docs at `http://localhost:8000/docs`).

## 1. Authentication & RBAC

All `/api/v1/*` endpoints (except `POST /auth/login`) require a `Bearer <JWT>` header.

| Endpoint | Method | Permission | Description |
|---|---|---|---|
| `/auth/login` | `POST` | Public | Exchange email & password for JWT + user profile |
| `/auth/register` | `POST` | `*` (Admin) | Create a new RBAC user |
| `/auth/me` | `GET` | Authenticated | Return current user & role permissions |
| `/auth/users` | `GET` | `audit:read` | List platform accounts |
| `/auth/roles` | `GET` | Authenticated | List RBAC roles and permission mappings |

---

## 2. Command Centre & Telemetry

| Endpoint | Method | Description |
|---|---|---|
| `/dashboard/summary` | `GET` | Returns all 12 Command Centre KPI metrics |
| `/dashboard/map` | `GET` | Returns GeoJSON polygons, route lines, markers, road closures, and simulated hospitals |
| `/dashboard/analytics` | `GET` | Supply vs demand charts, delivery/order breakdowns, agent latencies |
| `/dashboard/settings` | `GET` | Active LLM provider, external adapters, HITL guardrails |
| `/dashboard/audit-logs` | `GET` | Immutable audit trail (requires `audit:read`) |
| `/dashboard/notifications` | `GET` | Stakeholder alert log |

---

## 3. Emergency Operations, Optimization & Logistics

- **Disasters & Weather**: `GET /disasters`, `POST /disasters`, `GET /disasters/{id}/areas`, `GET /areas`, `POST /disasters/{id}/assess`, `GET /weather/alerts`, `GET /weather/forecast`
- **Camps & Demand**: `GET /camps`, `GET /resource-requests`, `POST /demand/calculate`, `POST /demand/forecast`, `GET /forecasts`
- **Suppliers & Inventory**: `GET /suppliers`, `POST /suppliers/compare`, `GET /suppliers/{id}`, `GET /warehouses`, `GET /inventory`, `POST /inventory/reserve`, `POST /inventory/update`
- **OR-Tools Optimization**: `POST /optimization/allocate`, `POST /optimization/vrptw`, `POST /optimization/simulate`
- **Routes & Fleet**: `GET /routes`, `POST /routes/find`, `POST /routes/recalculate`, `GET /vehicles`, `POST /vehicles/{id}/status`
- **Orders, HITL Approvals & Deliveries**: `GET /orders`, `POST /orders`, `GET /approvals`, `POST /approvals/{id}/decision`, `POST /orders/{id}/execute`, `GET /deliveries`, `POST /deliveries/{id}/incident`, `POST /deliveries/{id}/confirm`
- **Agents, MCP & Simulation**: `POST /workflows/trigger`, `GET /agents/executions`, `GET /agents/messages`, `GET /mcp/catalog`, `POST /mcp/invoke`, `GET /mcp/logs`, `POST /simulation/tick`, `POST /simulation/seed`

---

## 4. Real-Time WebSocket Events (`/ws/events`)

Connect to `ws://localhost:8000/ws/events`. Messages follow `{ "event": "<type>", "timestamp": "<iso8601>", "payload": {...} }`:

`disaster.detected`, `disaster.updated`, `weather.alert`, `demand.created`, `shortage.detected`, `supplier.matched`, `inventory.updated`, `allocation.completed`, `route.updated`, `vehicle.location.updated`, `order.created`, `order.approved`, `delivery.started`, `delivery.delayed`, `delivery.completed`, `agent.status.updated`.
