import React, { useEffect, useState } from "react";
import { AlertTriangle, CloudRain, Plus, ShieldAlert } from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { severityBadgeClass } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

export function DisastersPage() {
  const [disasters, setDisasters] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [forecast, setForecast] = useState<any[]>([]);
  const [assessment, setAssessment] = useState<any | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    disaster_type: "flood",
    region: "Secunderabad North Basin",
    title: "Secunderabad Nala Flash Flood (SIMULATED)",
    severity: "high",
    latitude: "17.4399",
    longitude: "78.4983",
    affected_population: "12000",
    description: "Simulated overflow along drainage corridor.",
  });

  const loadData = async () => {
    const [d, a, f] = await Promise.all([
      api.get<any[]>("/disasters"),
      api.get<any[]>("/weather/alerts?latitude=17.3753&longitude=78.4980&radius_km=40"),
      api.get<any[]>("/weather/forecast?latitude=17.3753&longitude=78.4980&forecast_hours=18"),
    ]);
    setDisasters(d);
    setAlerts(a);
    setForecast(
      f.map((pt: any) => ({
        time: new Date(pt.forecast_timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        rainfall: pt.rainfall,
        wind_speed: pt.wind_speed,
      }))
    );
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleAssess = async (disasterId: string) => {
    const res = await api.post(`/disasters/${disasterId}/assess`);
    setAssessment(res);
    await loadData();
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post("/disasters", {
      disaster_type: form.disaster_type,
      severity: form.severity,
      description: form.description,
      source: "operator_console",
      affected_population: Number(form.affected_population),
      is_simulated: true,
      location: {
        region: form.region,
        title: form.title,
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
      },
    });
    setShowForm(false);
    await loadData();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Disaster Monitoring &amp; Weather Intelligence</h1>
          <p className="text-sm text-slate-400">Active emergency registry, weighted risk scoring, and Open-Meteo / simulated alerts.</p>
        </div>
        <Button size="sm" onClick={() => setShowForm(!showForm)}>
          <Plus className="h-4 w-4" /> Register Emergency
        </Button>
      </div>

      {showForm && (
        <Card className="border-sky-500/40">
          <CardHeader><CardTitle>Register New Emergency Event (Simulated)</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <Input placeholder="Event Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
              <Input placeholder="Region" value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })} required />
              <Select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="moderate">Moderate</option>
                <option value="low">Low</option>
              </Select>
              <Select value={form.disaster_type} onChange={(e) => setForm({ ...form, disaster_type: e.target.value })}>
                <option value="flood">Flood</option>
                <option value="cyclone">Cyclone</option>
                <option value="earthquake">Earthquake</option>
                <option value="wildfire">Wildfire</option>
              </Select>
              <Input placeholder="Latitude" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} required />
              <Input placeholder="Longitude" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} required />
              <Input placeholder="Affected Population" type="number" value={form.affected_population} onChange={(e) => setForm({ ...form, affected_population: e.target.value })} required />
              <Input className="md:col-span-2" placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required />
              <div className="md:col-span-3 flex gap-2">
                <Button type="submit" size="sm">Submit Registration</Button>
                <Button type="button" variant="secondary" size="sm" onClick={() => setShowForm(false)}>Cancel</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><ShieldAlert className="h-4 w-4 text-rose-400" /> Active Emergencies</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {disasters.map((d) => (
              <div key={d.disaster_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold text-slate-100">{d.title}</div>
                  <div className="flex items-center gap-2">
                    {d.is_simulated && <Badge className="bg-amber-500/15 text-amber-300 border-amber-500/30">SIMULATED</Badge>}
                    <Badge className={severityBadgeClass(d.severity)}>{d.severity}</Badge>
                  </div>
                </div>
                <p className="text-xs text-slate-400">{d.description}</p>
                <div className="flex flex-wrap items-center justify-between text-xs pt-1 text-slate-300">
                  <span>Risk Score: <strong>{d.risk_score}/100</strong> &middot; Population: <strong>{d.affected_population.toLocaleString()}</strong></span>
                  <Button size="sm" variant="secondary" onClick={() => handleAssess(d.disaster_id)}>Assess Risk</Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><CloudRain className="h-4 w-4 text-sky-400" /> Weather Alerts &amp; Rainfall Forecast</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              {alerts.map((a, idx) => (
                <div key={idx} className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold text-amber-300">
                    <span className="flex items-center gap-1.5"><AlertTriangle className="h-3.5 w-3.5" /> {a.alert_type}</span>
                    <span>{a.severity.toUpperCase()}</span>
                  </div>
                  <p className="mt-1 text-slate-200">{a.description}</p>
                  <div className="mt-1 text-[10px] text-slate-400">Source: {a.source} | Simulated: {String(a.is_simulated)}</div>
                </div>
              ))}
            </div>
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={forecast}>
                  <XAxis dataKey="time" stroke="#64748b" fontSize={10} />
                  <YAxis stroke="#64748b" fontSize={10} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                  <Area type="monotone" dataKey="rainfall" stroke="#38bdf8" fill="#0ea5e9" fillOpacity={0.25} name="Rainfall (mm/hr)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {assessment && (
        <Card className="border-sky-500/40">
          <CardHeader><CardTitle>Latest Weighted Risk Assessment ({assessment.disaster_id})</CardTitle></CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="space-y-2">
              <div>Computed Score: <strong className="text-sky-300">{assessment.risk_score}/100</strong> (confidence {assessment.confidence})</div>
              {assessment.contributing_factors?.map((f: any, i: number) => (
                <div key={i} className="flex justify-between rounded bg-slate-950/70 px-3 py-1.5 border border-slate-800">
                  <span className="text-slate-300">{f.factor}</span>
                  <span className="text-sky-400 font-semibold">+{f.weight_score}</span>
                </div>
              ))}
            </div>
            <div className="space-y-1.5">
              <div className="font-semibold text-slate-200">Recommended Actions:</div>
              {assessment.recommended_actions?.map((act: string, i: number) => (
                <div key={i} className="rounded bg-slate-950/70 px-3 py-2 border border-slate-800 text-slate-300">{act}</div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
