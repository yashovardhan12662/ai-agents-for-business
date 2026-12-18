import React, { useEffect, useState } from "react";
import { Scale, Search, Store } from "lucide-react";
import { api } from "@/lib/api";
import { formatCurrencyINR, formatNumber } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

export function SuppliersPage() {
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [category, setCategory] = useState("");
  const [reqQty, setReqQty] = useState("1500");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<any | null>(null);
  const [detail, setDetail] = useState<any | null>(null);

  const loadSuppliers = async (cat = "") => {
    const q = cat ? `?resource_type=${encodeURIComponent(cat)}&required_quantity=${reqQty}` : "";
    const res = await api.get<any[]>(`/suppliers${q}`);
    setSuppliers(res);
  };

  useEffect(() => {
    loadSuppliers();
  }, []);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleCompare = async () => {
    const ids = selectedIds.length >= 2 ? selectedIds : suppliers.slice(0, 3).map((s) => s.supplier_id);
    if (ids.length === 0) return;
    const res = await api.post("/suppliers/compare", {
      supplier_ids: ids,
      resource_type: category || "water",
      required_quantity: Number(reqQty),
    });
    setComparison(res);
  };

  const inspectSupplier = async (id: string) => {
    const res = await api.get(`/suppliers/${id}`);
    setDetail(res);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Supplier Discovery &amp; Comparison</h1>
          <p className="text-sm text-slate-400">Regional suppliers scored by availability, reliability, cost, lead time, and verification.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select className="w-40" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All Categories</option>
            <option value="water">Water</option>
            <option value="food">Food</option>
            <option value="medicine">Medicine</option>
            <option value="hygiene">Hygiene</option>
            <option value="equipment">Equipment</option>
          </Select>
          <Input className="w-28" type="number" value={reqQty} onChange={(e) => setReqQty(e.target.value)} />
          <Button size="sm" variant="secondary" onClick={() => loadSuppliers(category)}>
            <Search className="h-3.5 w-3.5" /> Match
          </Button>
          <Button size="sm" onClick={handleCompare}>
            <Scale className="h-3.5 w-3.5" /> Compare ({selectedIds.length || "Top 3"})
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {suppliers.map((s) => (
          <Card key={s.supplier_id} className={selectedIds.includes(s.supplier_id) ? "border-sky-500" : ""}>
            <CardHeader>
              <div className="flex items-start justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Store className="h-4 w-4 text-indigo-400" /> {s.supplier_name}
                </CardTitle>
                <Badge className={s.verification_status === "verified" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-amber-500/20 text-amber-300 border-amber-500/30"}>
                  {s.verification_status}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <div className="text-slate-400">{s.region} &middot; Lead Time: {s.lead_time_hours}h</div>
              <div className="flex justify-between">
                <span>Reliability: <strong>{Math.round(s.reliability_score * 100)}%</strong></span>
                {s.distance !== undefined && <span>Distance: <strong>{s.distance} km</strong></span>}
              </div>
              {s.available_quantity !== undefined && (
                <div className="text-sky-300">Available Matching Stock: <strong>{formatNumber(s.available_quantity)}</strong> units</div>
              )}
              <div className="flex items-center gap-2 pt-1">
                <Button size="sm" variant="secondary" onClick={() => toggleSelect(s.supplier_id)}>
                  {selectedIds.includes(s.supplier_id) ? "Selected" : "Select to Compare"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => inspectSupplier(s.supplier_id)}>Details</Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {comparison && (
        <Card className="border-sky-500/40">
          <CardHeader><CardTitle>Multi-Criteria Supplier Comparison ({comparison.resource_type})</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="rounded bg-sky-500/10 border border-sky-500/30 p-3 text-sky-200">{comparison.recommendation_reason}</div>
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Rank</th>
                    <th className="py-2 pr-3">Supplier</th>
                    <th className="py-2 pr-3">Score</th>
                    <th className="py-2 pr-3">Available</th>
                    <th className="py-2 pr-3">Est. Total Cost</th>
                    <th className="py-2">Lead Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {comparison.ranked_suppliers?.map((r: any, idx: number) => (
                    <tr key={r.supplier_id}>
                      <td className="py-2 pr-3 font-bold">#{idx + 1}</td>
                      <td className="py-2 pr-3 font-medium">{r.supplier_name}</td>
                      <td className="py-2 pr-3 text-emerald-300 font-bold">{r.composite_score}/100</td>
                      <td className="py-2 pr-3">{formatNumber(r.available_quantity)} ({r.coverage_percent}%)</td>
                      <td className="py-2 pr-3">{formatCurrencyINR(r.estimated_total_inr)}</td>
                      <td className="py-2">{r.lead_time_hours}h</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {detail && (
        <Card>
          <CardHeader><CardTitle>Supplier Profile: {detail.supplier_name}</CardTitle></CardHeader>
          <CardContent className="text-xs space-y-2">
            <div>Address: {detail.address} &middot; Contact: {detail.contact_information?.email} ({detail.contact_information?.phone})</div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              {detail.inventory?.map((inv: any) => (
                <div key={inv.inventory_id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="font-semibold">{inv.product_name}</div>
                  <div className="text-slate-400">Avail: {formatNumber(inv.available_quantity)} {inv.unit} &middot; {formatCurrencyINR(inv.unit_price_inr)}/{inv.unit}</div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
