import React, { useEffect, useState } from "react";
import { BarChart3, Download } from "lucide-react";
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function AnalyticsPage() {
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    api.get("/dashboard/analytics").then(setData);
  }, []);

  const downloadReport = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `resqgrid-analytics-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Analytics &amp; Operational Reports</h1>
          <p className="text-sm text-slate-400">Supply vs. demand balance, delivery execution metrics, and AI agent response latency.</p>
        </div>
        <Button size="sm" variant="secondary" onClick={downloadReport}>
          <Download className="h-3.5 w-3.5" /> Export JSON Report
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><BarChart3 className="h-4 w-4 text-sky-400" /> Supply vs. Demand by Essential Category</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.supply_vs_demand || []}>
                <XAxis dataKey="product" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                <Legend />
                <Bar dataKey="available" fill="#38bdf8" name="Available Stock" radius={[4, 4, 0, 0]} />
                <Bar dataKey="demanded" fill="#f43f5e" name="Camp Demand" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reserved" fill="#f59e0b" name="Reserved" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>AI Agent Execution Latency (ms)</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.agent_metrics || []}>
                <XAxis dataKey="agent" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                <Bar dataKey="avg_ms" fill="#a855f7" name="Avg Duration (ms)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
