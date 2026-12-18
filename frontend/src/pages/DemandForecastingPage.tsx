import React, { useEffect, useState } from "react";
import { Calculator, TrendingUp } from "lucide-react";
import { api } from "@/lib/api";
import { formatNumber, severityBadgeClass } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

export function DemandForecastingPage() {
  const [camps, setCamps] = useState<any[]>([]);
  const [areas, setAreas] = useState<any[]>([]);
  const [forecasts, setForecasts] = useState<any[]>([]);
  const [selectedCamp, setSelectedCamp] = useState("");
  const [days, setDays] = useState("3");
  const [calcResult, setCalcResult] = useState<any | null>(null);

  const load = async () => {
    const [c, a, f] = await Promise.all([
      api.get<any[]>("/camps"),
      api.get<any[]>("/areas"),
      api.get<any[]>("/forecasts"),
    ]);
    setCamps(c);
    setAreas(a);
    setForecasts(f);
    if (c[0] && !selectedCamp) setSelectedCamp(c[0].camp_id);
  };

  useEffect(() => {
    load();
  }, []);

  const handleCalculate = async () => {
    if (!selectedCamp) return;
    const res = await api.post("/demand/calculate", {
      camp_id: selectedCamp,
      emergency_duration_days: Number(days),
    });
    setCalcResult(res);
    await load();
  };

  const handleAreaForecast = async (areaId: string) => {
    const res = await api.post("/demand/forecast", { area_id: areaId, forecast_days: Number(days) });
    setCalcResult({
      camp_name: `Area Forecast: ${res.area_name}`,
      affected_population: res.population_estimate,
      emergency_duration_days: res.forecast_days,
      items: res.resource_shortages.map((s: any) => ({
        resource_name: s.resource_name,
        category: "area_forecast",
        required_quantity: s.projected_demand,
        available_in_region: s.available_stock,
        shortage_quantity: s.shortage_quantity,
        unit: s.unit,
        priority: "high",
        calculation_method: `Surge area forecast (confidence ${res.confidence_score})`,
      })),
      assumptions: res.assumptions,
      limitations: res.limitations,
    });
    await load();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Demand Forecasting &amp; Shortage Detection</h1>
        <p className="text-sm text-slate-400">Sphere-standard relief consumption calculator with explicit assumptions and limitations.</p>
      </div>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><Calculator className="h-4 w-4 text-sky-400" /> Run Camp or Area Forecast</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="min-w-[260px]">
            <label className="block text-xs text-slate-400 mb-1">Target Relief Camp</label>
            <Select value={selectedCamp} onChange={(e) => setSelectedCamp(e.target.value)}>
              {camps.map((c) => <option key={c.camp_id} value={c.camp_id}>{c.name} ({c.current_occupancy} pop)</option>)}
            </Select>
          </div>
          <div className="w-32">
            <label className="block text-xs text-slate-400 mb-1">Duration (Days)</label>
            <Input type="number" min={1} max={30} value={days} onChange={(e) => setDays(e.target.value)} />
          </div>
          <Button onClick={handleCalculate}><TrendingUp className="h-4 w-4" /> Calculate Camp Demand</Button>
          {areas[0] && (
            <Button variant="secondary" onClick={() => handleAreaForecast(areas[0].affected_area_id)}>
              Forecast Zone ({areas[0].name.split(" ")[0]})
            </Button>
          )}
        </CardContent>
      </Card>

      {calcResult && (
        <Card className="border-sky-500/40">
          <CardHeader>
            <CardTitle>{calcResult.camp_name} ({formatNumber(calcResult.affected_population)} people, {calcResult.emergency_duration_days}d)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Resource</th>
                    <th className="py-2 pr-3">Required</th>
                    <th className="py-2 pr-3">Available in Region</th>
                    <th className="py-2 pr-3">Shortage</th>
                    <th className="py-2 pr-3">Priority</th>
                    <th className="py-2">Method</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {calcResult.items?.map((it: any, idx: number) => (
                    <tr key={idx}>
                      <td className="py-2 pr-3 font-medium">{it.resource_name}</td>
                      <td className="py-2 pr-3">{formatNumber(it.required_quantity)} {it.unit}</td>
                      <td className="py-2 pr-3">{formatNumber(it.available_in_region)}</td>
                      <td className="py-2 pr-3 font-bold text-rose-400">{formatNumber(it.shortage_quantity)}</td>
                      <td className="py-2 pr-3"><Badge className={severityBadgeClass(it.priority)}>{it.priority}</Badge></td>
                      <td className="py-2 text-slate-400">{it.calculation_method}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded border border-amber-500/30 bg-amber-500/10 p-3">
                <div className="font-semibold text-amber-300 mb-1">Disclosed Assumptions</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                  {calcResult.assumptions?.map((a: string, i: number) => <li key={i}>{a}</li>)}
                </ul>
              </div>
              <div className="rounded border border-rose-500/30 bg-rose-500/10 p-3">
                <div className="font-semibold text-rose-300 mb-1">Data Limitations</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                  {calcResult.limitations?.map((l: string, i: number) => <li key={i}>{l}</li>)}
                </ul>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>Forecast Audit History ({forecasts.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Target</th>
                <th className="py-2 pr-3">Horizon</th>
                <th className="py-2 pr-3">Population</th>
                <th className="py-2 pr-3">Confidence</th>
                <th className="py-2">Shortage Signals</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {forecasts.map((f) => (
                <tr key={f.id}>
                  <td className="py-2 pr-3 font-mono text-slate-400">{f.id}</td>
                  <td className="py-2 pr-3">{f.camp_id || f.area_id}</td>
                  <td className="py-2 pr-3">{f.horizon_days} days</td>
                  <td className="py-2 pr-3">{formatNumber(f.population_estimate)}</td>
                  <td className="py-2 pr-3">{f.confidence_score}</td>
                  <td className="py-2 text-amber-300">{f.shortages_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
