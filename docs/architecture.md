# RESQGRID AI — System Architecture

## 1. Overview

**RESQGRID AI** is an AI-powered emergency response and intelligent supply chain coordination platform engineered for disaster relief logistics (floods, earthquakes, cyclones, wildfires, and critical supply disruptions). It integrates real-time environmental monitoring, mathematical optimization (Google OR-Tools), spatial routing, standardized tool orchestration via the **Model Context Protocol (MCP)**, a 7-agent **LangGraph** collaboration workflow with **Human-in-the-Loop (HITL)** approval gates, and a real-time React + MapLibre command-centre dashboard.

---

## 2. Layered Architecture

```
+-------------------------------------------------------------------------+
|                    Frontend Command-Centre Dashboard                    |
|  React + TypeScript + Vite + Tailwind + shadcn/ui + MapLibre + Recharts |
|                   REST Client  <--->  WebSocket Client                  |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                         FastAPI Backend Gateway                         |
|  Auth/RBAC (JWT) | Rate Limiter | Idempotency | REST APIs | WS Hub      |
+-------------------+-----------------------------------+-----------------+
                    |                                   |
                    v                                   v
+---------------------------------------+   +-----------------------------+
|     LangGraph Agent Orchestrator      |   |  Real-Time Event Bus        |
|  - Shared State & Checkpointing       |   |  Redis Pub/Sub (+ fallback) |
|  - Conditional Replanning Edges       |   +-----------------------------+
|  - HITL interrupt() / Command(resume) |
|  - 7 Specialised AI Agents            |
+-------------------+-------------------+
                    |  (MCP SDK ClientSession: Streamable HTTP / In-Memory)
                    v
+-------------------------------------------------------------------------+
|                         RESQGRID MCP SERVER                             |
|  Official MCP Python SDK (FastMCP: Streamable HTTP + Stdio transports)  |
|  - Auth & Role/Tool Permission Guardrails | Input Validation            |
|  - Untrusted Data Sanitizer | Audit Logging (mcp_tool_logs)             |
|  - 28 MCP Tools (Domains A-J) | 7 MCP Resources | 6 MCP Prompts         |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                     Domain Services & OR-Tools Engine                   |
|  Disaster | Weather | Demand | Supplier | Inventory | Optimization      |
|  Routing  | Fleet   | Orders | Approvals | Delivery  | Audit/Notify     |
+------------------------------------+------------------------------------+
                                     |
          +--------------------------+--------------------------+
          v                                                     v
+---------------------------------------+   +-----------------------------+
|    PostgreSQL + PostGIS + Redis       |   |   External Service Adapters |
|  - 25 Relational & Geospatial Tables  |   |  - Open-Meteo (Weather)     |
|  - Transactional Stock Locking        |   |  - OpenStreetMap (GIS)      |
|  - Alembic Schema Migrations          |   |  - OSRM / GraphHopper       |
+---------------------------------------+   |  - GPS Telemetry Simulator  |
                                            |  - Notification Provider    |
                                            +-----------------------------+
```

---

## 3. Core Architectural Principles

1. **Strict MCP Tool Boundary**: AI agents do not import SQLAlchemy sessions or query PostgreSQL directly. Every read/write action goes through the **RESQGRID MCP SERVER**, ensuring uniform schema validation, RBAC permission checks, untrusted-input sanitization, and persistent audit logging (`mcp_tool_logs` and `audit_logs`).
2. **Mathematical Optimization vs. LLM Reasoning Separation**: Resource allocation and Vehicle Routing with Time Windows (VRPTW) are solved deterministically by **Google OR-Tools** (`pywraplp` / `pywrapcp`). The Gemini / configured LLM interprets constraints, summarizes trade-offs, and explains allocations without fabricating numbers.
3. **Human-in-the-Loop (HITL) Governance**: AI agents can forecast demand, match suppliers, compute allocations, generate candidate routes, and prepare draft `relief_orders`, but cannot approve spending, reserve beyond policy thresholds, dispatch vehicles, declare routes unconditionally safe, or confirm deliveries. LangGraph's `interrupt()` pauses execution until an authorized `emergency_manager` or `admin` approves or rejects in the Approval Centre, resuming via `Command(resume=...)`.
4. **Uncertainty & Data Freshness**: External weather, OSM, and OSRM responses carry explicit `data_freshness`, `source`, `confidence`, and `is_simulated` flags. Routes never claim "100% safe" based on incomplete API feeds; instead, route confidence and known hazards are surfaced for operational verification.
5. **Untrusted Data Handling**: Incoming supplier messages, field incident reports, and external API payloads are sanitized and tagged as untrusted content before entering agent prompts, preventing prompt injection.
6. **Provider & Adapter Replaceability**: LLM providers (Gemini primary via `google-genai`, OpenAI-compatible/Ollama/local fallback) and external services (Open-Meteo, OSM, OSRM, Notification) implement clean abstract adapter interfaces.

---

## 4. 7-Agent Collaboration & 12-Step Workflow

| Step | Agent / Actor | Action | MCP Tools Used |
|---|---|---|---|
| 1 | Disaster Intelligence Agent | Detects flood warning / weather anomaly | `get_weather_alerts`, `get_weather_forecast`, `get_disaster_status` |
| 2 | Disaster Intelligence Agent | Assesses severity & identifies affected regions | `get_affected_areas`, `assess_disaster_risk` |
| 3 | Demand Forecasting Agent | Calculates food, water, medicine & camp shortages | `calculate_resource_demand`, `forecast_future_demand`, `check_inventory` |
| 4 | Supplier Discovery Agent | Locates nearby verified suppliers & warehouses | `find_suppliers`, `compare_suppliers`, `get_supplier_details`, `check_inventory` |
| 5 | Resource Allocation Agent | Solves priority & equity-constrained LP via OR-Tools | `optimize_resource_allocation`, `optimize_vehicle_assignment`, `simulate_relief_scenario` |
| 6 | Route Optimization Agent | Computes candidate routes avoiding flood hazards & closures | `find_safe_routes`, `get_vehicle_locations` |
| 7 | Logistics Coordinator Agent | Drafts relief orders & requests human approval | `create_relief_order`, `request_order_approval` |
| 8 | Emergency Manager (Human) | Reviews & approves/rejects in Approval Centre | LangGraph `interrupt()` -> `Command(resume=...)` |
| 9 | Logistics Coordinator Agent | Executes approved order, reserves stock, assigns vehicle | `execute_approved_order`, `reserve_inventory`, `assign_vehicle` |
| 10 | Monitoring & Comm Agent | Tracks live GPS deliveries & notifies stakeholders | `track_delivery`, `get_vehicle_locations`, `confirm_delivery` |
| 11 | Monitoring + Route/Logistics | Detects road closure/delay -> conditional replanning | `report_delivery_incident`, `recalculate_route` |
| 12 | Real-Time WebSocket Hub | Broadcasts all 16 event types to Command Dashboard | WebSocket + Redis Pub/Sub |

---

## 5. Security, Reliability, and Auditability

- **Authentication**: Short-lived JWT Bearer tokens (`HS256`) with RBAC roles (`admin`, `emergency_manager`, `logistics_operator`, `field_responder`, `auditor`, `viewer`) + MCP service tokens with scoped permissions.
- **Transactional Integrity**: `reserve_inventory` uses atomic database locks (`SELECT ... FOR UPDATE` on PostgreSQL, atomic conditional update on SQLite) to prevent overselling under concurrent requests.
- **Idempotency**: Sensitive mutation APIs and workflow triggers accept `Idempotency-Key` headers / keys to prevent duplicate orders or reservations across retries.
- **Rate Limiting & Retries**: Sliding-window rate limiter on HTTP/MCP endpoints; exponential backoff with jitter and strict timeouts on external HTTP adapters (`httpx`).
- **Complete Audit Trail**: Every user action, approval decision, agent execution, inter-agent message, and MCP tool invocation is persisted in `audit_logs`, `agent_executions`, `agent_messages`, and `mcp_tool_logs`.
