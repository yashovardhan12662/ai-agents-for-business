import React, { useState } from "react";
import { Compass, FlaskConical, Truck } from "lucide-react";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function AllocationPage() {
  const [allocation, setAllocation] = useState<any | null>(null);
  const [vrptw, setVrptw] = useState<any | null>(null);
  const [scenario, setScenario] = useState<any | null>(null);
  const [demandMult, setDemandMult] = useState("1.35");
  const [supplyMult, setSupplyMult] = useState("0.85");
  const [busy, setBusy] = useState(false);

  const runAllocation = async () => {
    setBusy(true);
    try {
      const res = await api.post("/optimization/allocate", { disaster_id: "dis-hyd-flood-01" });
      setAllocation(res);
    } finally {
      setBusy(false);
    }
  };

  const runVrptw = async () => {
    setBusy(true);
    try {
      const res = await api.post("/optimization/vrptw");
      setVrptw(res);
    } finally {
      setBusy(false);
    }
  };

  const runScenario = async () => {
    setBusy(true);
    try {
      const res = await api.post("/optimization/simulate", {
        disaster_id: "dis-hyd-flood-01",
        demand_multiplier: Number(demandMult),
        supply_multiplier: Number(supplyMult),
      });
      setScenario(res);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">OR-Tools Resource Allocation &amp; VRPTW</h1>
          <p className="text-sm text-slate-400">Deterministic Mixed-Integer LP allocation, Time-Window Vehicle Routing, and scenario stress testing.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={runAllocation} disabled={busy}>
            <Compass className="h-3.5 w-3.5" /> Solve Allocation (LP/MIP)
          </Button>
          <Button size="sm" variant="secondary" onClick={runVrptw} disabled={busy}>
            <Truck className="h-3.5 w-3.5" /> Solve Vehicle Routing (VRPTW)
          </Button>
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm flex items-center gap-2"><FlaskConical className="h-4 w-4 text-purple-400" /> Stress Scenario Simulator</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3 text-xs">
          <div className="w-36">
            <label className="block text-slate-400 mb-1">Demand Multiplier</label>
            <Input type="number" step="0.05" value={demandMult} onChange={(e) => setDemandMult(e.target.value)} />
          </div>
          <div className="w-36">
            <label className="block text-slate-400 mb-1">Supply Multiplier</label>
            <Input type="number" step="0.05" value={supplyMult} onChange={(e) => setSupplyMult(e.target.value)} />
          </div>
          <Button size="sm" variant="secondary" onClick={runScenario} disabled={busy}>Run Stress Simulation</Button>
        </CardContent>
      </Card>

      {allocation && (
        <Card className="border-sky-500/40">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>{allocation.solver_name}</CardTitle>
              <Badge className="bg-emerald-500/20 text-emerald-300 border-emerald-500/30">{allocation.optimization_status}</Badge>
            </div>
            <p className="text-xs text-sky-300">{allocation.explanation}</p>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Warehouse</th>
                  <th className="py-2 pr-3">Relief Camp</th>
                  <th className="py-2 pr-3">Product</th>
                  <th className="py-2 pr-3">Allocated</th>
                  <th className="py-2 pr-3">Weight (kg)</th>
                  <th className="py-2">Distance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {allocation.allocation_plan?.map((row: any, i: number) => (
                  <tr key={i}>
                    <td className="py-2 pr-3 font-medium">{row.warehouse_name}</td>
                    <td className="py-2 pr-3">{row.camp_name}</td>
                    <td className="py-2 pr-3">{row.product_name}</td>
                    <td className="py-2 pr-3 font-bold text-emerald-300">{formatNumber(row.quantity)} {row.unit}</td>
                    <td className="py-2 pr-3">{row.weight_kg}</td>
                    <td className="py-2">{row.distance_km} km</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {vrptw && (
        <Card className="border-emerald-500/40">
          <CardHeader>
            <CardTitle>{vrptw.solver_name} ({vrptw.optimization_status}) &middot; {vrptw.total_distance_km} km total</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            {vrptw.vehicle_assignments?.map((va: any) => (
              <div key={va.vehicle_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-1.5">
                <div className="flex justify-between font-semibold">
                  <span className="text-sky-300">{va.callsign}</span>
                  <span>Util: {va.utilization_percent}% ({va.total_load_kg}/{va.capacity_kg} kg)</span>
                </div>
                {va.stops?.map((st: any, idx: number) => (
                  <div key={idx} className="text-slate-300">
                    &rarr; {st.delivery_ref} ({st.demand_kg} kg, ETA +{st.eta_minutes} min)
                  </div>
                ))}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {scenario && (
        <Card className="border-purple-500/40">
          <CardHeader><CardTitle>Scenario Comparison: {scenario.scenario_name}</CardTitle></CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="rounded bg-slate-950/70 p-3 border border-slate-800">
              <div className="text-slate-400">Baseline Allocated</div>
              <div className="text-xl font-bold">{formatNumber(scenario.delivery_performance?.baseline_fill_units)} units</div>
            </div>
            <div className="rounded bg-slate-950/70 p-3 border border-slate-800">
              <div className="text-slate-400">Scenario Allocated</div>
              <div className="text-xl font-bold text-amber-300">{formatNumber(scenario.delivery_performance?.scenario_fill_units)} units</div>
            </div>
            <div className="rounded bg-slate-950/70 p-3 border border-slate-800">
              <div className="text-slate-400">Unmet Camps (Scenario)</div>
              <div className="text-xl font-bold text-rose-400">{scenario.comparison_metrics?.scenario_unmet_camps}</div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
