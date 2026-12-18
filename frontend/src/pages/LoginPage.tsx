import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, ShieldAlert } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

const DEMO_ACCOUNTS = [
  { label: "Emergency Manager (HITL Approver)", email: "manager@resqgrid.ai", pw: "ResqManager!2026", role: "emergency_manager" },
  { label: "Platform Admin", email: "admin@resqgrid.ai", pw: "ResqAdmin!2026", role: "admin" },
  { label: "Logistics Operator", email: "operator@resqgrid.ai", pw: "ResqOperator!2026", role: "logistics_operator" },
  { label: "Field Responder", email: "responder@resqgrid.ai", pw: "ResqField!2026", role: "field_responder" },
  { label: "Compliance Auditor", email: "auditor@resqgrid.ai", pw: "ResqAudit!2026", role: "auditor" },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("manager@resqgrid.ai");
  const [password, setPassword] = useState("ResqManager!2026");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err: any) {
      setError(err?.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 bg-[radial-gradient(circle_at_top,_rgba(14,165,233,0.14),transparent_55%)] p-4">
      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
        <Card className="flex flex-col justify-between border-sky-500/30 bg-slate-900/90">
          <CardHeader>
            <div className="flex items-center gap-3 mb-2">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-sky-500/20 border border-sky-400/40 text-sky-400">
                <ShieldAlert className="h-6 w-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-wider text-slate-100">RESQGRID AI</h1>
                <p className="text-xs text-sky-400">Emergency Response &amp; Supply Chain Command</p>
              </div>
            </div>
            <CardTitle className="pt-2">Operator Sign In</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Email Address</label>
                <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
                <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
              </div>
              {error && (
                <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-2 text-xs text-rose-300">
                  {error}
                </div>
              )}
              <Button type="submit" className="w-full" disabled={loading}>
                <Lock className="h-4 w-4" />
                {loading ? "Authenticating..." : "Authenticate & Enter Command Centre"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="border-slate-800 bg-slate-900/65">
          <CardHeader>
            <CardTitle className="text-sm">RBAC Demo Roles (Hyderabad Flood Simulation)</CardTitle>
            <p className="text-xs text-slate-400">
              Select a role below to inspect human-in-the-loop permissions, MCP tool scoping, and audit enforcement.
            </p>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => {
                  setEmail(acc.email);
                  setPassword(acc.pw);
                }}
                className="w-full text-left rounded-lg border border-slate-800 bg-slate-950/80 hover:border-sky-500/50 p-3 transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-100">{acc.label}</span>
                  <Badge className="bg-slate-800 text-sky-300 border-slate-700 text-[10px]">{acc.role}</Badge>
                </div>
                <div className="mt-1 text-[11px] text-slate-400 font-mono">{acc.email}</div>
              </button>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
