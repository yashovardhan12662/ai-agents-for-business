import React, { useEffect, useState } from "react";
import { Lock, Settings, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function SettingsPage() {
  const [settings, setSettings] = useState<any | null>(null);
  const [roles, setRoles] = useState<any[]>([]);
  const [notifications, setNotifications] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);

  useEffect(() => {
    api.get("/dashboard/settings").then(setSettings);
    api.get<any[]>("/auth/roles").then(setRoles);
    api.get<any[]>("/dashboard/notifications?limit=15").then(setNotifications);
    api.get<any[]>("/dashboard/audit-logs?limit=25").then(setAuditLogs).catch(() => setAuditLogs([]));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">System Settings, RBAC &amp; Audit Trail</h1>
        <p className="text-sm text-slate-400">Adapter configuration, LLM provider status, HITL thresholds, and compliance logs.</p>
      </div>

      {settings && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <Card>
            <CardHeader><CardTitle className="text-sm flex items-center gap-2"><Settings className="h-4 w-4 text-sky-400" /> Runtime &amp; Adapters</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              <div className="flex justify-between"><span>Database Backend</span><strong>{settings.database_backend}</strong></div>
              <div className="flex justify-between"><span>LLM Provider</span><strong>{settings.llm_provider}</strong></div>
              <div className="flex justify-between"><span>Weather Adapter</span><strong>{settings.external_adapters?.weather}</strong></div>
              <div className="flex justify-between"><span>Routing Adapter</span><strong>{settings.external_adapters?.routing}</strong></div>
              <div className="flex justify-between"><span>GIS / Hospitals</span><strong>{settings.external_adapters?.osm}</strong></div>
              <div className="flex justify-between"><span>Notifications</span><strong>{settings.external_adapters?.notifications}</strong></div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-sm flex items-center gap-2"><Lock className="h-4 w-4 text-emerald-400" /> Security &amp; HITL Guardrails</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              <div className="flex justify-between"><span>Autonomous Spend Limit</span><strong>₹{settings.guardrails?.auto_approve_max_cost_inr} (HITL Required)</strong></div>
              <div className="flex justify-between"><span>Reservation Approval Threshold</span><strong>{settings.guardrails?.approval_reservation_threshold_units} units</strong></div>
              <div className="flex justify-between"><span>API Rate Limit</span><strong>{settings.guardrails?.rate_limit_requests_per_minute} req/min</strong></div>
              <div className="flex justify-between"><span>Redis Pub/Sub</span><strong>{settings.redis_enabled ? "Enabled" : "In-Memory Fallback"}</strong></div>
            </CardContent>
          </Card>
        </div>
      )}

      <Card>
        <CardHeader><CardTitle className="text-sm flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-sky-400" /> RBAC Roles Matrix ({roles.length})</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {roles.map((r) => (
            <div key={r.id} className="rounded border border-slate-800 bg-slate-950/70 p-3 space-y-1.5">
              <Badge className="bg-sky-500/15 text-sky-300 border-sky-500/30">{r.name}</Badge>
              <div className="text-slate-300">{r.description}</div>
              <div className="text-[10px] font-mono text-slate-400">{(r.permissions || []).slice(0, 6).join(", ")}...</div>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle className="text-sm">Notifications Log ({notifications.length})</CardTitle></CardHeader>
          <CardContent className="max-h-72 overflow-y-auto space-y-2 text-xs">
            {notifications.map((n) => (
              <div key={n.id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="font-semibold text-slate-200">{n.title}</div>
                <div className="text-slate-400 mt-0.5">{n.message}</div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-sm">Immutable Audit Trail ({auditLogs.length})</CardTitle></CardHeader>
          <CardContent className="max-h-72 overflow-y-auto space-y-2 text-xs">
            {auditLogs.length === 0 ? (
              <div className="text-slate-400">Audit logs require <code>audit:read</code> permission (Emergency Manager, Admin, or Auditor).</div>
            ) : (
              auditLogs.map((a) => (
                <div key={a.id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="flex justify-between font-semibold">
                    <span className="text-sky-300">{a.action}</span>
                    <span className="text-slate-400">{a.actor_role}</span>
                  </div>
                  <div className="text-[11px] font-mono text-slate-400 mt-0.5">{a.resource_type}:{a.resource_id}</div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
