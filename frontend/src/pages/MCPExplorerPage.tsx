import React, { useEffect, useState } from "react";
import { Cpu, Play, Terminal } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "@/components/ui/primitives";

export function MCPExplorerPage() {
  const [catalog, setCatalog] = useState<any | null>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [selectedTool, setSelectedTool] = useState("get_disaster_status");
  const [argsText, setArgsText] = useState("{}");
  const [output, setOutput] = useState<string>("");
  const [error, setError] = useState<string>("");

  const load = async () => {
    const [cat, lg] = await Promise.all([api.get("/mcp/catalog"), api.get<any[]>("/mcp/logs?limit=40")]);
    setCatalog(cat);
    setLogs(lg);
  };

  useEffect(() => {
    load();
  }, []);

  const handleInvoke = async () => {
    setError("");
    setOutput("");
    try {
      const parsed = JSON.parse(argsText || "{}");
      const res = await api.post("/mcp/invoke", { tool_name: selectedTool, arguments: parsed });
      setOutput(JSON.stringify(res.result, null, 2));
      await load();
    } catch (err: any) {
      setError(err.message || "Tool execution failed");
    }
  };

  const activeToolMeta = catalog?.tools?.find((t: any) => t.name === selectedTool);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">RESQGRID MCP Server Explorer</h1>
          <p className="text-sm text-slate-400">
            Inspect all {catalog?.tools?.length ?? 28} MCP tools, {catalog?.resources?.length ?? 7} resources, {catalog?.prompts?.length ?? 6} prompts, and audited executions.
          </p>
        </div>
        <div className="flex gap-2">
          {catalog?.transports?.map((tr: string) => (
            <Badge key={tr} className="bg-sky-500/15 text-sky-300 border-sky-500/30">{tr}</Badge>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><Terminal className="h-4 w-4 text-sky-400" /> Interactive MCP Tool Tester</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div>
              <label className="block text-slate-400 mb-1">Select MCP Tool ({catalog?.tools?.length ?? 0})</label>
              <Select
                value={selectedTool}
                onChange={(e) => {
                  setSelectedTool(e.target.value);
                  if (e.target.value === "optimize_resource_allocation" || e.target.value === "assess_disaster_risk" || e.target.value === "get_affected_areas") {
                    setArgsText('{"disaster_id": "dis-hyd-flood-01"}');
                  } else if (e.target.value === "get_weather_alerts") {
                    setArgsText('{"latitude": 17.3753, "longitude": 78.4980, "radius_km": 35}');
                  } else {
                    setArgsText("{}");
                  }
                }}
              >
                {(catalog?.tools || []).map((t: any) => (
                  <option key={t.name} value={t.name}>{t.name}</option>
                ))}
              </Select>
            </div>
            {activeToolMeta && (
              <div className="rounded border border-slate-800 bg-slate-950/70 p-2.5 text-slate-300 space-y-1">
                <div>{activeToolMeta.description}</div>
                <div className="font-mono text-[10px] text-slate-400">
                  Schema: {JSON.stringify(activeToolMeta.input_schema?.properties || {})}
                </div>
              </div>
            )}
            <div>
              <label className="block text-slate-400 mb-1">JSON Arguments</label>
              <textarea
                rows={4}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 font-mono text-xs text-slate-100"
                value={argsText}
                onChange={(e) => setArgsText(e.target.value)}
              />
            </div>
            <Button size="sm" onClick={handleInvoke}><Play className="h-3.5 w-3.5" /> Invoke via MCP Client</Button>
            {error && <div className="rounded border border-rose-500/40 bg-rose-500/15 p-2.5 text-rose-300">{error}</div>}
            {output && (
              <pre className="max-h-64 overflow-auto rounded border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
                {output}
              </pre>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><Cpu className="h-4 w-4 text-purple-400" /> MCP Resources &amp; Prompts</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div>
              <div className="font-semibold text-slate-200 mb-1.5">Read-Only Resources ({catalog?.resources?.length ?? 0})</div>
              <div className="space-y-1.5">
                {(catalog?.resources || []).map((r: any) => (
                  <div key={r.uri} className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2">
                    <div className="font-mono text-sky-300">{r.uri}</div>
                    <div className="text-slate-400">{r.description}</div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <div className="font-semibold text-slate-200 mb-1.5">Reusable Prompts ({catalog?.prompts?.length ?? 0})</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                {(catalog?.prompts || []).map((p: any) => (
                  <div key={p.name} className="rounded border border-slate-800 bg-slate-950/70 px-2.5 py-2">
                    <div className="font-mono text-purple-300">{p.name}</div>
                    <div className="text-[11px] text-slate-400">{p.description}</div>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>MCP Tool Execution Audit History ({logs.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Tool Name</th>
                <th className="py-2 pr-3">Caller Agent / User</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Latency</th>
                <th className="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 pr-3 font-mono font-semibold text-sky-300">{l.tool_name}</td>
                  <td className="py-2 pr-3">{l.caller_agent} ({l.caller_user_id})</td>
                  <td className="py-2 pr-3">{l.caller_role}</td>
                  <td className="py-2 pr-3">
                    <Badge className={l.status === "success" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-rose-500/20 text-rose-300 border-rose-500/30"}>
                      {l.status}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3">{l.duration_ms} ms</td>
                  <td className="py-2 text-slate-400">{new Date(l.created_at).toLocaleTimeString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
