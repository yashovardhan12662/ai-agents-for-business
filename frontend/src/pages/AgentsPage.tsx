import React, { useEffect, useState } from "react";
import { Bot, Play, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

const AGENTS_ROSTER = [
  { name: "Disaster Intelligence Agent", role: "Weather & risk assessment", tools: "get_disaster_status, get_weather_alerts, get_weather_forecast, get_affected_areas, assess_disaster_risk" },
  { name: "Demand Forecasting Agent", role: "Camp rations & shortage forecasts", tools: "calculate_resource_demand, forecast_future_demand, check_inventory" },
  { name: "Supplier Discovery Agent", role: "Regional sourcing & comparison", tools: "find_suppliers, compare_suppliers, get_supplier_details, check_inventory" },
  { name: "Resource Allocation Agent", role: "OR-Tools LP & VRPTW optimization", tools: "optimize_resource_allocation, optimize_vehicle_assignment, simulate_relief_scenario" },
  { name: "Route Optimization Agent", role: "Safe corridor & blockage detouring", tools: "find_safe_routes, recalculate_route, get_vehicle_locations" },
  { name: "Logistics Coordinator Agent", role: "Orders, HITL requests & dispatch", tools: "create_relief_order, request_order_approval, execute_approved_order, assign_vehicle" },
  { name: "Monitoring and Communication Agent", role: "Delivery tracking & replan triggers", tools: "track_delivery, report_delivery_incident, confirm_delivery, get_vehicle_locations" },
];

export function AgentsPage() {
  const { lastEventTick } = useAuth();
  const [executions, setExecutions] = useState<any[]>([]);
  const [messages, setMessages] = useState<any[]>([]);
  const [simBlockage, setSimBlockage] = useState(true);
  const [running, setRunning] = useState(false);
  const [wfResult, setWfResult] = useState<any | null>(null);

  const load = async () => {
    const [ex, msg] = await Promise.all([
      api.get<any[]>("/agents/executions?limit=35"),
      api.get<any[]>("/agents/messages?limit=35"),
    ]);
    setExecutions(ex);
    setMessages(msg);
  };

  useEffect(() => {
    load();
  }, [lastEventTick]);

  const triggerWorkflow = async () => {
    setRunning(true);
    try {
      const res = await api.post("/workflows/trigger", {
        disaster_id: "dis-hyd-flood-01",
        simulate_road_blockage: simBlockage,
      });
      setWfResult(res);
      await load();
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">AI Agent Monitoring (LangGraph Orchestrator)</h1>
          <p className="text-sm text-slate-400">7 specialised agents invoking capabilities strictly via the RESQGRID MCP Server.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input type="checkbox" checked={simBlockage} onChange={(e) => setSimBlockage(e.target.checked)} />
            Simulate Road Blockage &amp; Auto-Replan
          </label>
          <Button size="sm" variant="secondary" onClick={load}><RefreshCw className="h-3.5 w-3.5" /></Button>
          <Button size="sm" onClick={triggerWorkflow} disabled={running}>
            <Play className="h-3.5 w-3.5" /> {running ? "Executing Workflow..." : "Launch 12-Step Workflow"}
          </Button>
        </div>
      </div>

      {wfResult && (
        <Card className="border-sky-500/40">
          <CardHeader>
            <CardTitle className="text-sm">Workflow Thread {wfResult.thread_id} &mdash; Status: {wfResult.status}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs space-y-2">
            <div className="text-sky-200">{wfResult.allocation_summary?.summary}</div>
            <div className="text-slate-300">
              Proposed Orders: <strong>{wfResult.proposed_orders?.length || 0}</strong> &middot; Approval Requests Paused at Gate: <strong>{wfResult.approval_requests?.length || 0}</strong>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
        {AGENTS_ROSTER.map((a) => {
          const latest = executions.find((e) => e.agent_name === a.name);
          return (
            <Card key={a.name}>
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between gap-1">
                  <CardTitle className="text-xs flex items-center gap-1.5">
                    <Bot className="h-4 w-4 text-purple-400 shrink-0" /> {a.name}
                  </CardTitle>
                  <Badge className="bg-emerald-500/15 text-emerald-300 border-emerald-500/30 text-[10px]">
                    {latest ? latest.status : "ready"}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="text-[11px] space-y-1.5 text-slate-400">
                <div className="text-slate-200">{a.role}</div>
                <div className="font-mono text-[10px] text-sky-400/90">MCP: {a.tools}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle>Agent Execution Telemetry ({executions.length})</CardTitle></CardHeader>
          <CardContent className="max-h-96 overflow-y-auto space-y-2 text-xs">
            {executions.map((e) => (
              <div key={e.id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5 flex items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-slate-200">{e.agent_name} &middot; <span className="text-sky-400">{e.step_name}</span></div>
                  <div className="text-[11px] text-slate-400 font-mono">Thread {e.thread_id} &middot; {JSON.stringify(e.output_summary)}</div>
                </div>
                <div className="text-right shrink-0">
                  <Badge className="bg-slate-800 text-emerald-300 border-slate-700 text-[10px]">{e.status}</Badge>
                  <div className="text-[10px] text-slate-500 mt-1">{e.duration_ms} ms</div>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Inter-Agent State Handoffs ({messages.length})</CardTitle></CardHeader>
          <CardContent className="max-h-96 overflow-y-auto space-y-2 text-xs">
            {messages.map((m) => (
              <div key={m.id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="flex justify-between font-semibold text-slate-200">
                  <span>{m.from_agent} &rarr; {m.to_agent}</span>
                  <Badge className="bg-purple-500/15 text-purple-300 border-purple-500/30 text-[10px]">{m.message_type}</Badge>
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">{JSON.stringify(m.payload)}</div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
