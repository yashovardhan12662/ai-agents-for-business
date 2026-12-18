import React, { useEffect, useState } from "react";
import { Package, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { formatCurrencyINR, formatNumber } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

export function InventoryPage() {
  const [items, setItems] = useState<any[]>([]);
  const [warehouses, setWarehouses] = useState<any[]>([]);
  const [whFilter, setWhFilter] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [adjustWh, setAdjustWh] = useState("");
  const [adjustProd, setAdjustProd] = useState("");
  const [adjustQty, setAdjustQty] = useState("100");
  const [feedback, setFeedback] = useState("");

  const load = async () => {
    const params = new URLSearchParams();
    if (whFilter) params.set("warehouse_id", whFilter);
    if (catFilter) params.set("resource_type", catFilter);
    const [inv, wh] = await Promise.all([
      api.get<any[]>(`/inventory${params.toString() ? `?${params.toString()}` : ""}`),
      api.get<any[]>("/warehouses"),
    ]);
    setItems(inv);
    setWarehouses(wh);
    if (!adjustWh && wh[0]) setAdjustWh(wh[0].warehouse_id);
    if (!adjustProd && inv[0]) setAdjustProd(inv[0].product_id);
  };

  useEffect(() => {
    load();
  }, [whFilter, catFilter]);

  const handleRestock = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback("");
    try {
      const res = await api.post("/inventory/update", {
        warehouse_id: adjustWh,
        resource_id: adjustProd,
        quantity_change: Number(adjustQty),
        transaction_type: Number(adjustQty) >= 0 ? "restock" : "adjust",
        reference_id: `MANUAL-${Date.now()}`,
      });
      setFeedback(`Updated stock: ${res.previous_quantity} -> ${res.updated_quantity} (tx ${res.transaction_id})`);
      await load();
    } catch (err: any) {
      setFeedback(`Error: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Warehouse &amp; Supplier Inventory</h1>
          <p className="text-sm text-slate-400">Transactional stock visibility, reserved allocations, and atomic restock/adjust ledger.</p>
        </div>
        <div className="flex items-center gap-2">
          <Select className="w-48" value={whFilter} onChange={(e) => setWhFilter(e.target.value)}>
            <option value="">All Depots &amp; Suppliers</option>
            {warehouses.map((w) => <option key={w.warehouse_id} value={w.warehouse_id}>{w.name}</option>)}
          </Select>
          <Select className="w-36" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
            <option value="">All Categories</option>
            <option value="water">Water</option>
            <option value="food">Food</option>
            <option value="medicine">Medicine</option>
            <option value="hygiene">Hygiene</option>
            <option value="equipment">Equipment</option>
          </Select>
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm flex items-center gap-2"><Plus className="h-4 w-4 text-sky-400" /> Record Warehouse Stock Transaction</CardTitle></CardHeader>
        <CardContent>
          <form onSubmit={handleRestock} className="flex flex-wrap items-end gap-3">
            <div className="min-w-[210px]">
              <label className="block text-xs text-slate-400 mb-1">Warehouse</label>
              <Select value={adjustWh} onChange={(e) => setAdjustWh(e.target.value)}>
                {warehouses.map((w) => <option key={w.warehouse_id} value={w.warehouse_id}>{w.name}</option>)}
              </Select>
            </div>
            <div className="min-w-[220px]">
              <label className="block text-xs text-slate-400 mb-1">Resource Product</label>
              <Select value={adjustProd} onChange={(e) => setAdjustProd(e.target.value)}>
                <option value="prod-water-20l">Potable Drinking Water (20L)</option>
                <option value="prod-food-kit">Ready-to-Eat Meal Pack</option>
                <option value="prod-med-ors">Emergency Medical &amp; ORS Kit</option>
                <option value="prod-hyg-kit">Flood Hygiene Kit</option>
                <option value="prod-eqp-tarp">Tarpaulin &amp; Solar Pack</option>
              </Select>
            </div>
            <div className="w-32">
              <label className="block text-xs text-slate-400 mb-1">Quantity (+/-)</label>
              <Input type="number" value={adjustQty} onChange={(e) => setAdjustQty(e.target.value)} required />
            </div>
            <Button type="submit" size="sm">Commit Transaction</Button>
          </form>
          {feedback && <div className="mt-2 text-xs text-sky-300">{feedback}</div>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><Package className="h-4 w-4 text-emerald-400" /> Inventory Ledger ({items.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Location</th>
                <th className="py-2 pr-3">Item</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Available</th>
                <th className="py-2 pr-3">Reserved</th>
                <th className="py-2 pr-3">Unit Price</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {items.map((it) => (
                <tr key={it.inventory_id}>
                  <td className="py-2 pr-3 font-medium text-slate-200">{it.warehouse_name || it.supplier_name}</td>
                  <td className="py-2 pr-3">{it.item_name}</td>
                  <td className="py-2 pr-3 capitalize text-slate-400">{it.category}</td>
                  <td className="py-2 pr-3 font-bold text-emerald-300">{formatNumber(it.available_quantity)} {it.unit}</td>
                  <td className="py-2 pr-3 text-amber-300">{formatNumber(it.reserved_quantity)}</td>
                  <td className="py-2 pr-3">{formatCurrencyINR(it.unit_price_inr)}</td>
                  <td className="py-2">
                    <Badge className={it.stock_status === "adequate" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-rose-500/20 text-rose-300 border-rose-500/30"}>
                      {it.stock_status}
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
