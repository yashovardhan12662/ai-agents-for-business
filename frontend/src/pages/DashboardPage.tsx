import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  CheckSquare,
  Clock,
  Navigation,
  Package,
  Play,
  RefreshCw,
  ShieldAlert,
  Store,
  Tent,
  Truck,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { formatNumber } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

interface SummaryData {
  active_disasters: number;
  critical_alerts: number;
  total_affected_population: number;
  active_relief_camps: number;
  available_resources_units: number;
  critical_supply_shortages: number;
  available_suppliers: number;
  active_delivery_vehicles: number;
  completed_deliveries: number;
  delayed_deliveries: number;
  active_ai_agents: number;
  pending_approvals: number;
  simulation_mode: boolean;
  generated_at: string;
}

export function DashboardPage() {
  const { events, lastEventTick } = useAuth();
  const [summary, setSummary] = useState<SummaryData | null>(null);
  const [workflowStatus, setWorkflowStatus] = useState<string>("");
  const [running, setRunning] = useState(false);

  const loadSummary = async () => {
    try {
      const res = await api.get<SummaryData>("/dashboard/summary");
      setSummary(res);
    } catch {
      // handled gracefully
    }
  };

  useEffect(() => {
    loadSummary();
  }, [lastEventTick]);

  const handleRunWorkflow = async () => {
    setRunning(true);
    setWorkflowStatus("Launching 7-Agent LangGraph orchestration via RESQGRID MCP Server...");
    try {
      const res = await api.post("/workflows/trigger", {
        disaster_id: "dis-hyd-flood-01",
        simulate_road_blockage: true,
      });
      setWorkflowStatus(
        `Workflow ${res.thread_id} status: ${res.status}. ${res.approval_requests?.length ?? 0} order(s) awaiting Emergency Manager approval.`
      );
      await loadSummary();
    } catch (err: any) {
      setWorkflowStatus(`Workflow failed: ${err.message}`);
    } finally {
      setRunning(false);
    }
  };

  const handleGpsTick = async () => {
    await api.post("/simulation/tick");
    await loadSummary();
  };

  const kpis = summary
    ? [
        { label: "Active Disasters", value: summary.active_disasters, icon: ShieldAlert, tone: "text-rose-400", to: "/disasters" },
        { label: "Critical Emergency Alerts", value: summary.critical_alerts, icon: AlertTriangle, tone: "text-amber-400", to: "/disasters" },
        { label: "Total Affected Population", value: formatNumber(summary.total_affected_population), icon: Users, tone: "text-sky-400", to: "/areas" },
        { label: "Active Relief Camps", value: summary.active_relief_camps, icon: Tent, tone: "text-cyan-400", to: "/camps" },
        { label: "Available Resources", value: formatNumber(summary.available_resources_units), icon: Package, tone: "text-emerald-400", to: "/inventory" },
        { label: "Critical Supply Shortages", value: summary.critical_supply_shortages, icon: AlertTriangle, tone: "text-rose-400", to: "/demand" },
        { label: "Available Suppliers", value: summary.available_suppliers, icon: Store, tone: "text-indigo-400", to: "/suppliers" },
        { label: "Active Delivery Vehicles", value: summary.active_delivery_vehicles, icon: Truck, tone: "text-sky-400", to: "/fleet" },
        { label: "Completed Deliveries", value: summary.completed_deliveries, icon: CheckCircle2, tone: "text-emerald-400", to: "/deliveries" },
        { label: "Delayed Deliveries", value: summary.delayed_deliveries, icon: Clock, tone: "text-amber-400", to: "/deliveries" },
        { label: "AI Agent Status (Active)", value: `${summary.active_ai_agents} / 7`, icon: Bot, tone: "text-purple-400", to: "/agents" },
        { label: "Pending Approvals", value: summary.pending_approvals, icon: CheckSquare, tone: "text-rose-300", to: "/approvals" },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Command Centre Dashboard</h1>
          <p className="text-sm text-slate-400">
            Real-time multi-agent disaster response, OR-Tools supply optimization, and HITL governance.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="secondary" size="sm" onClick={handleGpsTick}>
            <Navigation className="h-3.5 w-3.5" /> Step GPS Simulation
          </Button>
          <Button variant="secondary" size="sm" onClick={loadSummary}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
          <Button size="sm" onClick={handleRunWorkflow} disabled={running}>
            <Play className="h-3.5 w-3.5" /> {running ? "Running Agents..." : "Run Multi-Agent Workflow"}
          </Button>
        </div>
      </div>

      {workflowStatus && (
        <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 px-4 py-3 text-xs text-sky-200 flex flex-wrap items-center justify-between gap-2">
          <span>{workflowStatus}</span>
          <Link to="/approvals" className="font-semibold underline text-sky-300 hover:text-sky-200">
            Open Approval Centre &rarr;
          </Link>
        </div>
      )}

      {/* 12 Required Operational KPI Widgets */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Link key={kpi.label} to={kpi.to}>
              <Card className="hover:border-sky-500/40 transition-colors h-full">
                <CardContent className="p-4 flex items-center justify-between">
                  <div>
                    <div className="text-xs font-medium text-slate-400">{kpi.label}</div>
                    <div className="mt-1.5 text-2xl font-bold text-slate-100">{kpi.value}</div>
                  </div>
                  <div className={`p-2.5 rounded-lg bg-slate-950 border border-slate-800 ${kpi.tone}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* Live WebSocket Event Stream & Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-sky-400" /> Real-Time WebSocket Event Feed
            </CardTitle>
            <Badge className="bg-emerald-500/15 text-emerald-300 border-emerald-500/30">Live Pub/Sub</Badge>
          </CardHeader>
          <CardContent className="space-y-2 max-h-80 overflow-y-auto">
            {events.length === 0 ? (
              <div className="text-xs text-slate-400 py-8 text-center">
                Listening on <code>/ws/events</code>. Trigger a workflow, GPS simulation tick, or approval action to observe live events.
              </div>
            ) : (
              events.map((ev, idx) => (
                <div
                  key={`${ev.timestamp}-${idx}`}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-950/70 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <Badge className="bg-sky-500/15 text-sky-300 border-sky-500/30 text-[10px]">{ev.event}</Badge>
                    <span className="text-slate-300 truncate max-w-md">{JSON.stringify(ev.payload)}</span>
                  </div>
                  <span className="text-[11px] text-slate-500 shrink-0">
                    {new Date(ev.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Operational Modules</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <Link to="/map" className="block rounded-lg border border-slate-800 bg-slate-950/70 p-3 hover:border-sky-500/40">
              <div className="font-semibold text-slate-100">Interactive Hyderabad Flood Map</div>
              <div className="text-slate-400 mt-0.5">Inspect inundated Musi zones, blocked Chaderghat bridge, camps, and fleet.</div>
            </Link>
            <Link to="/allocation" className="block rounded-lg border border-slate-800 bg-slate-950/70 p-3 hover:border-sky-500/40">
              <div className="font-semibold text-slate-100">OR-Tools Allocation &amp; VRPTW</div>
              <div className="text-slate-400 mt-0.5">Compute priority-weighted LP distribution &amp; vehicle routing plans.</div>
            </Link>
            <Link to="/approvals" className="block rounded-lg border border-slate-800 bg-slate-950/70 p-3 hover:border-sky-500/40">
              <div className="font-semibold text-slate-100">Human Approval Centre</div>
              <div className="text-slate-400 mt-0.5">Review proposed relief orders and resume paused LangGraph workflows.</div>
            </Link>
            <Link to="/mcp" className="block rounded-lg border border-slate-800 bg-slate-950/70 p-3 hover:border-sky-500/40">
              <div className="font-semibold text-slate-100">RESQGRID MCP Explorer</div>
              <div className="text-slate-400 mt-0.5">Browse &amp; invoke all 28 MCP tools, 7 resources, and execution logs.</div>
            </Link>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
