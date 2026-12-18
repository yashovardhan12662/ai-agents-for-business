import React, { useEffect, useState } from "react";
import { Navigation, Truck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { severityBadgeClass } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "@/components/ui/primitives";

export function FleetPage() {
  const { lastEventTick } = useAuth();
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [selectedVeh, setSelectedVeh] = useState("");
  const [newStatus, setNewStatus] = useState("available");

  const load = async () => {
    const res = await api.get<any[]>("/vehicles");
    setVehicles(res);
    if (!selectedVeh && res[0]) setSelectedVeh(res[0].vehicle_id);
  };

  useEffect(() => {
    load();
  }, [lastEventTick]);

  const handleTick = async () => {
    await api.post("/simulation/tick");
    await load();
  };

  const handleStatusUpdate = async () => {
    if (!selectedVeh) return;
    await api.post(`/vehicles/${selectedVeh}/status`, { status: newStatus });
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Vehicle Fleet GPS Tracking</h1>
          <p className="text-sm text-slate-400">10-vehicle relief fleet with simulated live GPS coordinates and operational telemetry.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select className="w-40" value={selectedVeh} onChange={(e) => setSelectedVeh(e.target.value)}>
            {vehicles.map((v) => <option key={v.vehicle_id} value={v.vehicle_id}>{v.callsign}</option>)}
          </Select>
          <Select className="w-36" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
            <option value="available">available</option>
            <option value="in_transit">in_transit</option>
            <option value="delayed">delayed</option>
            <option value="maintenance">maintenance</option>
          </Select>
          <Button size="sm" variant="secondary" onClick={handleStatusUpdate}>Update Status</Button>
          <Button size="sm" onClick={handleTick}><Navigation className="h-3.5 w-3.5" /> Step GPS Tick</Button>
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><Truck className="h-4 w-4 text-sky-400" /> Fleet Telemetry ({vehicles.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Callsign</th>
                <th className="py-2 pr-3">Reg. No.</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Capacity</th>
                <th className="py-2 pr-3">GPS Coordinates</th>
                <th className="py-2 pr-3">Speed</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {vehicles.map((v) => (
                <tr key={v.vehicle_id}>
                  <td className="py-2 pr-3 font-semibold text-sky-300">{v.callsign}</td>
                  <td className="py-2 pr-3 font-mono">{v.registration_number}</td>
                  <td className="py-2 pr-3 capitalize">{v.vehicle_type.replace("_", " ")}</td>
                  <td className="py-2 pr-3">{v.capacity_kg} kg</td>
                  <td className="py-2 pr-3 font-mono text-slate-300">
                    {v.coordinates.latitude.toFixed(4)}, {v.coordinates.longitude.toFixed(4)}
                  </td>
                  <td className="py-2 pr-3">{v.speed} km/h</td>
                  <td className="py-2">
                    <Badge className={v.current_status === "delayed" ? severityBadgeClass("critical") : v.current_status === "available" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-sky-500/20 text-sky-300 border-sky-500/30"}>
                      {v.current_status}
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
