import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Truck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { severityBadgeClass } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function DeliveriesPage() {
  const { lastEventTick } = useAuth();
  const [deliveries, setDeliveries] = useState<any[]>([]);
  const [orders, setOrders] = useState<any[]>([]);
  const [recipientId, setRecipientId] = useState("camp-lead-malakpet");
  const [evidenceRef, setEvidenceRef] = useState("POD-SIGN-HYD-2026");
  const [msg, setMsg] = useState("");

  const load = async () => {
    const [d, o] = await Promise.all([api.get<any[]>("/deliveries"), api.get<any[]>("/orders")]);
    setDeliveries(d);
    setOrders(o);
  };

  useEffect(() => {
    load();
  }, [lastEventTick]);

  const handleReportIncident = async (deliveryId: string, loc: any) => {
    setMsg("");
    try {
      const res = await api.post(`/deliveries/${deliveryId}/incident`, {
        incident_type: "road_closure",
        location: loc || { latitude: 17.3736, longitude: 78.4922 },
        description: "SIMULATED field alert: Waterlogging road blockage; automated rerouting triggered.",
      });
      setMsg(`Incident ${res.incident_id} logged. Replanning triggered: ${res.replanning_triggered}.`);
      await load();
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  const handleConfirm = async (deliveryId: string, expectedQty: number) => {
    setMsg("");
    try {
      const res = await api.post(`/deliveries/${deliveryId}/confirm`, {
        received_quantity: expectedQty || 100,
        recipient_id: recipientId,
        evidence_reference: evidenceRef,
      });
      setMsg(`Delivery confirmed (${res.delivery_confirmation}) by ${res.recipient_id}.`);
      await load();
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Delivery Management &amp; Incident Replanning</h1>
        <p className="text-sm text-slate-400">Monitor active shipments, report blockages for automated rerouting, and record authorized recipient confirmations.</p>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm">Authorized Recipient Proof-of-Delivery Defaults</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Input className="w-56" placeholder="Recipient ID" value={recipientId} onChange={(e) => setRecipientId(e.target.value)} />
          <Input className="w-64" placeholder="Evidence / Waybill Ref" value={evidenceRef} onChange={(e) => setEvidenceRef(e.target.value)} />
        </CardContent>
      </Card>

      {msg && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">{msg}</div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {deliveries.map((d) => (
          <Card key={d.delivery_id}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Truck className="h-4 w-4 text-sky-400" /> {d.tracking_code}
                </CardTitle>
                <Badge className={d.delivery_status === "delayed" ? severityBadgeClass("critical") : d.delivery_status === "delivered" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-sky-500/20 text-sky-300 border-sky-500/30"}>
                  {d.delivery_status}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <div>Order: <span className="font-mono">{d.order_id}</span> &middot; Vehicle: <span className="font-mono">{d.vehicle_id || "Unassigned"}</span></div>
              <div>Expected Units: <strong>{d.expected_quantity}</strong> &middot; Received: <strong>{d.received_quantity}</strong> &middot; Delay: <strong>{d.delay_information?.delay_minutes || 0} min</strong></div>
              {d.delay_information?.incidents?.length > 0 && (
                <div className="rounded border border-rose-500/30 bg-rose-500/10 p-2 text-rose-200">
                  {d.delay_information.incidents.map((inc: any) => (
                    <div key={inc.incident_id}>[{inc.incident_type}] {inc.description}</div>
                  ))}
                </div>
              )}
              {d.delivery_status !== "delivered" && (
                <div className="flex flex-wrap gap-2 pt-1">
                  <Button size="sm" variant="danger" onClick={() => handleReportIncident(d.delivery_id, d.vehicle_location)}>
                    <AlertTriangle className="h-3.5 w-3.5" /> Report Blockage &amp; Reroute
                  </Button>
                  <Button size="sm" variant="success" onClick={() => handleConfirm(d.delivery_id, d.expected_quantity)}>
                    <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Receipt
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Relief Orders ({orders.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Order #</th>
                <th className="py-2 pr-3">Camp</th>
                <th className="py-2 pr-3">Total Cost</th>
                <th className="py-2 pr-3">Priority</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {orders.map((o) => (
                <tr key={o.order_id}>
                  <td className="py-2 pr-3 font-mono font-semibold">{o.order_number}</td>
                  <td className="py-2 pr-3">{o.destination_camp_id}</td>
                  <td className="py-2 pr-3">₹{o.total_cost.toLocaleString("en-IN")}</td>
                  <td className="py-2 pr-3"><Badge className={severityBadgeClass(o.delivery_priority)}>{o.delivery_priority}</Badge></td>
                  <td className="py-2"><Badge className="bg-slate-800 text-slate-200 border-slate-700">{o.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
