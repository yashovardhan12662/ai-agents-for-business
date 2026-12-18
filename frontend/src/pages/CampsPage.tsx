import React, { useEffect, useState } from "react";
import { Tent } from "lucide-react";
import { api } from "@/lib/api";
import { formatNumber, severityBadgeClass } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function CampsPage() {
  const [camps, setCamps] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([api.get<any[]>("/camps"), api.get<any[]>("/resource-requests")]).then(([c, r]) => {
      setCamps(c);
      setRequests(r);
    });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Relief Camps &amp; Active Resource Requests</h1>
        <p className="text-sm text-slate-400">Live occupancy tracking and 20 camp supply requests across Hyderabad.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {camps.map((c) => {
          const pct = Math.min(100, Math.round((c.current_occupancy / Math.max(1, c.capacity)) * 100));
          return (
            <Card key={c.camp_id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Tent className="h-4 w-4 text-emerald-400" /> {c.name}
                  </CardTitle>
                  <Badge className="bg-sky-500/15 text-sky-300 border-sky-500/30">P{c.priority_level}</Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="text-slate-400">{c.address}</div>
                <div>
                  <div className="flex justify-between mb-1">
                    <span>Occupancy: <strong>{formatNumber(c.current_occupancy)}</strong> / {formatNumber(c.capacity)}</span>
                    <span className="text-sky-300 font-semibold">{pct}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                    <div className="h-full bg-emerald-500" style={{ width: `${pct}%` }} />
                  </div>
                </div>
                <div className="text-slate-400">Lead: {c.contact_name} &middot; {c.is_simulated ? "SIMULATED" : "VERIFIED"}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader><CardTitle>Camp Resource Requests ({requests.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Camp</th>
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">Requested</th>
                <th className="py-2 pr-3">Fulfilled</th>
                <th className="py-2 pr-3">Priority</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {requests.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 font-mono text-slate-400">{r.id}</td>
                  <td className="py-2 pr-3 font-medium text-slate-200">{r.camp_name}</td>
                  <td className="py-2 pr-3">{r.product_name}</td>
                  <td className="py-2 pr-3 font-semibold">{formatNumber(r.requested_quantity)} {r.unit}</td>
                  <td className="py-2 pr-3">{formatNumber(r.fulfilled_quantity)}</td>
                  <td className="py-2 pr-3"><Badge className={severityBadgeClass(r.priority)}>{r.priority}</Badge></td>
                  <td className="py-2"><Badge className="bg-slate-800 text-slate-300 border-slate-700">{r.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
