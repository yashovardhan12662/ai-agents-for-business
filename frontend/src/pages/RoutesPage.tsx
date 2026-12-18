import React, { useEffect, useState } from "react";
import { AlertTriangle, Route as RouteIcon } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "@/components/ui/primitives";

export function RoutesPage() {
  const [routes, setRoutes] = useState<any[]>([]);
  const [warehouses, setWarehouses] = useState<any[]>([]);
  const [camps, setCamps] = useState<any[]>([]);
  const [originWh, setOriginWh] = useState("");
  const [destCamp, setDestCamp] = useState("");
  const [computed, setComputed] = useState<any[]>([]);

  const load = async () => {
    const [r, w, c] = await Promise.all([
      api.get<any[]>("/routes"),
      api.get<any[]>("/warehouses"),
      api.get<any[]>("/camps"),
    ]);
    setRoutes(r);
    setWarehouses(w);
    setCamps(c);
    if (!originWh && w[0]) setOriginWh(w[0].warehouse_id);
    if (!destCamp && c[0]) setDestCamp(c[0].camp_id);
  };

  useEffect(() => {
    load();
  }, []);

  const handleFind = async () => {
    const wh = warehouses.find((x) => x.warehouse_id === originWh);
    const camp = camps.find((x) => x.camp_id === destCamp);
    if (!wh || !camp) return;
    const res = await api.post<any[]>("/routes/find", {
      origin: { label: wh.name, latitude: wh.latitude, longitude: wh.longitude },
      destination: { label: camp.name, latitude: camp.latitude, longitude: camp.longitude },
      vehicle_type: "heavy_truck",
      disaster_id: "dis-hyd-flood-01",
    });
    setComputed(res);
    await load();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Route Optimization &amp; Hazard Avoidance</h1>
        <p className="text-sm text-slate-400">
          Candidate corridor generation avoiding reported road closures and flood zones. Field verification is always mandatory.
        </p>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm">Compute Candidate Safe Routes</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="min-w-[230px]">
            <label className="block text-xs text-slate-400 mb-1">Origin Warehouse</label>
            <Select value={originWh} onChange={(e) => setOriginWh(e.target.value)}>
              {warehouses.map((w) => <option key={w.warehouse_id} value={w.warehouse_id}>{w.name}</option>)}
            </Select>
          </div>
          <div className="min-w-[230px]">
            <label className="block text-xs text-slate-400 mb-1">Destination Camp</label>
            <Select value={destCamp} onChange={(e) => setDestCamp(e.target.value)}>
              {camps.map((c) => <option key={c.camp_id} value={c.camp_id}>{c.name}</option>)}
            </Select>
          </div>
          <Button size="sm" onClick={handleFind}><RouteIcon className="h-3.5 w-3.5" /> Compute Candidate Routes</Button>
        </CardContent>
      </Card>

      {computed.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {computed.map((r) => (
            <Card key={r.route_id} className="border-sky-500/40">
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">{r.corridor_label}</CardTitle>
                  <Badge className="bg-sky-500/15 text-sky-300 border-sky-500/30">Conf: {Math.round(r.route_confidence * 100)}%</Badge>
                </div>
              </CardHeader>
              <CardContent className="text-xs space-y-2">
                <div>Distance: <strong>{r.distance_km} km</strong> &middot; ETA: <strong>{r.estimated_duration} min</strong></div>
                <div>Hazards Intersected: <strong>{r.known_hazards?.length || 0}</strong> &middot; Closures: <strong>{r.road_closures?.length || 0}</strong></div>
                <div className="rounded bg-amber-500/10 border border-amber-500/30 p-2 text-amber-200 flex gap-1.5">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>{r.safety_disclaimer}</span>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Active &amp; Historical Route Registry ({routes.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Route ID</th>
                <th className="py-2 pr-3">Origin &rarr; Destination</th>
                <th className="py-2 pr-3">Distance</th>
                <th className="py-2 pr-3">ETA</th>
                <th className="py-2 pr-3">Confidence</th>
                <th className="py-2 pr-3">Hazards / Closures</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {routes.map((r) => (
                <tr key={r.route_id}>
                  <td className="py-2 pr-3 font-mono text-slate-400">{r.route_id}</td>
                  <td className="py-2 pr-3">{r.origin_label} &rarr; {r.destination_label}</td>
                  <td className="py-2 pr-3">{r.distance_km} km</td>
                  <td className="py-2 pr-3">{r.estimated_duration} min</td>
                  <td className="py-2 pr-3">{Math.round(r.route_confidence * 100)}%</td>
                  <td className="py-2 pr-3">{(r.known_hazards?.length || 0)} hz / {(r.road_closures?.length || 0)} blk</td>
                  <td className="py-2">
                    <Badge className={r.status === "blocked" ? "bg-rose-500/20 text-rose-300 border-rose-500/30" : "bg-sky-500/20 text-sky-300 border-sky-500/30"}>
                      {r.status}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
