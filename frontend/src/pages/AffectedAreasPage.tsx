import React, { useEffect, useState } from "react";
import { AlertOctagon, MapPin, Shield } from "lucide-react";
import { api } from "@/lib/api";
import { formatNumber, severityBadgeClass } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function AffectedAreasPage() {
  const [areas, setAreas] = useState<any[]>([]);
  const [forecast, setForecast] = useState<any | null>(null);

  useEffect(() => {
    api.get<any[]>("/areas").then(setAreas);
  }, []);

  const handleForecast = async (areaId: string) => {
    const res = await api.post("/demand/forecast", { area_id: areaId, forecast_days: 5 });
    setForecast(res);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Affected Areas &amp; Road Closures</h1>
        <p className="text-sm text-slate-400">Geo-bounded inundation zones, shelter accessibility, water levels, and reported closures.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {areas.map((a) => (
          <Card key={a.affected_area_id}>
            <CardHeader>
              <div className="flex items-start justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <MapPin className="h-4 w-4 text-rose-400" /> {a.name}
                </CardTitle>
                <Badge className={severityBadgeClass(a.risk_level)}>{a.risk_level}</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded bg-slate-950/70 p-2 border border-slate-800">
                  <div className="text-slate-400">Population</div>
                  <div className="text-sm font-bold">{formatNumber(a.population)}</div>
                </div>
                <div className="rounded bg-slate-950/70 p-2 border border-slate-800">
                  <div className="text-slate-400">Water Depth</div>
                  <div className="text-sm font-bold text-sky-400">{a.water_level_m} m</div>
                </div>
              </div>
              <div className="flex items-center justify-between text-slate-300">
                <span className="flex items-center gap-1.5"><Shield className="h-3.5 w-3.5 text-emerald-400" /> Accessible Shelters</span>
                <strong>{a.accessible_shelters}</strong>
              </div>
              {a.road_closures?.length > 0 && (
                <div className="rounded border border-rose-500/30 bg-rose-500/10 p-2 text-rose-200 space-y-1">
                  <div className="font-semibold flex items-center gap-1"><AlertOctagon className="h-3.5 w-3.5" /> Road Closures</div>
                  {a.road_closures.map((rc: any, idx: number) => (
                    <div key={idx}>{rc.road_name}: {rc.reason}</div>
                  ))}
                </div>
              )}
              <Button size="sm" variant="secondary" className="w-full" onClick={() => handleForecast(a.affected_area_id)}>
                Forecast 5-Day Area Demand
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      {forecast && (
        <Card className="border-sky-500/40">
          <CardHeader><CardTitle>5-Day Area Demand Forecast: {forecast.area_name}</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="text-slate-300">
              Estimated Shelter Population: <strong>{formatNumber(forecast.population_estimate)}</strong> &middot; Confidence: <strong>{forecast.confidence_score}</strong>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <div className="font-semibold text-amber-300 mb-1">Assumptions</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                  {forecast.assumptions?.map((x: string, i: number) => <li key={i}>{x}</li>)}
                </ul>
              </div>
              <div>
                <div className="font-semibold text-rose-300 mb-1">Data Limitations</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                  {forecast.limitations?.map((x: string, i: number) => <li key={i}>{x}</li>)}
                </ul>
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
