# RESQGRID AI
### AI-Powered Emergency Response & Intelligent Supply Chain Coordination Platform

**RESQGRID AI** is a full-stack disaster logistics command platform combining a **FastAPI** backend, an official **MCP 2.x Server (`RESQGRID MCP SERVER`)**, **7 specialised LangGraph AI agents** powered by **Gemini** (with configurable OpenAI/Ollama/deterministic fallback), **Google OR-Tools** LP & VRPTW optimization, **PostgreSQL + PostGIS + Redis**, and an interactive **React + TypeScript + MapLibre GL + Recharts** command dashboard.

---

## Core Capabilities

- **28 Standardized MCP Tools, 7 Resources & 6 Prompts**: Exposed over Streamable HTTP (`/mcp`) and Stdio via the official `mcp` Python SDK with RBAC permissions, rate limiting, untrusted-input sanitization, and persistent `mcp_tool_logs`.
- **7-Agent LangGraph Collaboration**: Disaster Intelligence, Demand Forecasting, Supplier Discovery, Resource Allocation (OR-Tools LP/VRPTW), Route Optimization, Logistics Coordinator, and Monitoring & Communication agents communicating strictly through MCP tools.
- **Human-in-the-Loop (HITL) Governance**: LangGraph `interrupt()` pauses before procurement/dispatch (`Command(resume=...)`) until an authorized `emergency_manager` or `admin` approves in the **Approval Centre**.
- **Mathematical Optimization**: `pywraplp` (CBC) for multi-warehouse equity-aware allocation and `pywrapcp` for Vehicle Routing Problem with Time Windows (VRPTW).
- **Hyderabad Flood Demonstration Scenario** *(explicitly marked `is_simulated=True`)*: 1 flood emergency, 3 affected areas (with Chaderghat Bridge closure), 3 relief camps, 5 suppliers, 3 warehouses, 10 GPS vehicles, 20 resource requests, and 1 delayed shipment triggering automatic replanning.

---

## Quick Start (Local Development)

### 1. Configure Environment
```bash
cp .env.example .env
# Optionally set GEMINI_API_KEY in .env (a grounded deterministic fallback runs if omitted)
```

### 2. Backend & MCP Server
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- REST API & Swagger UI: `http://localhost:8000/docs`
- MCP Streamable HTTP endpoint: `http://localhost:8000/mcp`
- Standalone MCP Stdio server: `python -m app.mcp.server --transport stdio`

### 3. Frontend Command Dashboard
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### Demo Credentials
| Role | Email | Password |
|---|---|---|
| Emergency Manager (HITL Approver) | `manager@resqgrid.ai` | `ResqManager!2026` |
| Admin | `admin@resqgrid.ai` | `ResqAdmin!2026` |
| Logistics Operator | `operator@resqgrid.ai` | `ResqOperator!2026` |
| Field Responder | `responder@resqgrid.ai` | `ResqField!2026` |
| Auditor | `auditor@resqgrid.ai` | `ResqAudit!2026` |

---

## Docker Deployment (PostgreSQL + PostGIS + Redis)

```bash
cp .env.example .env
docker compose up --build
```
- Command Dashboard: `http://localhost:3000`
- Backend API: `http://localhost:8000/docs`
- Standalone MCP HTTP Server: `http://localhost:8001/mcp`

---

## Testing

### Backend (Unit, Integration, MCP, LangGraph HITL, OR-Tools, RBAC)
```bash
cd backend
pytest -v
```

### Frontend
```bash
cd frontend
npm run build
npm test
```

---

## Safety & Operational Disclaimers

- Demo scenarios, simulated weather feeds, simulated GPS coordinates, and mock suppliers carry `is_simulated=true` and must never be treated as verified real-world infrastructure data.
- Route planners always return `verification_required=true` and safety disclaimers; AI agents never bypass human approval gates or invent supplier inventory.

## Documentation
- [System Architecture](docs/architecture.md)
- [Database Schema (25 Tables + PostGIS)](docs/database-schema.md)
- [REST & WebSocket API](docs/api.md)
- [MCP Server Setup](docs/mcp-setup.md)
