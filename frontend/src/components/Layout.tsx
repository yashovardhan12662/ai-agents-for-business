import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  CheckSquare,
  Compass,
  Cpu,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  MapPin,
  Menu,
  Package,
  Radio,
  Route as RouteIcon,
  Settings,
  ShieldAlert,
  Store,
  Tent,
  TrendingUp,
  Truck,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Badge, Button } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

const NAV_GROUPS = [
  {
    label: "Command",
    items: [
      { to: "/", label: "Command Centre", icon: LayoutDashboard },
      { to: "/map", label: "Live Emergency Map", icon: MapIcon },
      { to: "/disasters", label: "Disaster Monitoring", icon: AlertTriangle },
      { to: "/areas", label: "Affected Areas", icon: MapPin },
      { to: "/camps", label: "Relief Camps", icon: Tent },
    ],
  },
  {
    label: "Supply Chain & Optimization",
    items: [
      { to: "/demand", label: "Demand Forecasting", icon: TrendingUp },
      { to: "/suppliers", label: "Supplier Management", icon: Store },
      { to: "/inventory", label: "Warehouse Inventory", icon: Package },
      { to: "/allocation", label: "Resource Allocation", icon: Compass },
      { to: "/routes", label: "Route Optimization", icon: RouteIcon },
    ],
  },
  {
    label: "Dispatch & Governance",
    items: [
      { to: "/fleet", label: "Vehicle Fleet Tracking", icon: Truck },
      { to: "/deliveries", label: "Delivery Management", icon: Activity },
      { to: "/approvals", label: "Approval Centre", icon: CheckSquare },
    ],
  },
  {
    label: "AI, MCP & Platform",
    items: [
      { to: "/agents", label: "AI Agent Monitoring", icon: Bot },
      { to: "/mcp", label: "MCP Tool Explorer", icon: Cpu },
      { to: "/analytics", label: "Analytics & Reports", icon: BarChart3 },
      { to: "/settings", label: "System Settings", icon: Settings },
    ],
  },
];

export function Layout() {
  const { user, logout, wsConnected, events } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col bg-slate-950 border-r border-slate-800/80">
      <div className="flex items-center justify-between px-4 py-4 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/20 border border-sky-400/40 text-sky-400">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wider text-slate-100">RESQGRID AI</div>
            <div className="text-[10px] uppercase tracking-widest text-sky-400">Emergency Command</div>
          </div>
        </div>
        <button className="lg:hidden text-slate-400" onClick={() => setSidebarOpen(false)}>
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              {group.label}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setSidebarOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors",
                        isActive
                          ? "bg-sky-500/15 text-sky-300 border border-sky-500/30"
                          : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <div className="border-t border-slate-800/80 p-3 space-y-2 bg-slate-950/90">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400 truncate">{user?.full_name}</span>
          <Badge className="bg-sky-500/15 text-sky-300 border-sky-500/30 text-[10px]">
            {user?.role_name}
          </Badge>
        </div>
        <Button variant="secondary" size="sm" className="w-full" onClick={logout}>
          <LogOut className="h-3.5 w-3.5" /> Sign Out
        </Button>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-950 text-slate-100">
      <aside className="hidden lg:block w-64 shrink-0">{navContent}</aside>

      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 h-full">{navContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setSidebarOpen(false)} />
        </div>
      )}

      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <header className="flex items-center justify-between gap-3 border-b border-slate-800/80 bg-slate-950/95 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden rounded-md p-1.5 text-slate-300 hover:bg-slate-800"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate font-medium">
                HYDERABAD FLOOD SCENARIO — SIMULATED TELEMETRY &amp; DEMO RESOURCES CLEARLY TAGGED
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <div className="hidden sm:flex items-center gap-1.5 text-xs">
              <Radio className={cn("h-3.5 w-3.5", wsConnected ? "text-emerald-400 animate-pulse" : "text-slate-500")} />
              <span className={wsConnected ? "text-emerald-300" : "text-slate-400"}>
                {wsConnected ? "WS Live" : "WS Reconnecting"}
              </span>
            </div>
            {events[0] && (
              <span className="hidden md:inline-block max-w-[260px] truncate rounded border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
                Latest: <strong className="text-sky-400">{events[0].event}</strong>
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto bg-[radial-gradient(ellipse_at_top,_rgba(14,165,233,0.06),transparent_60%)] p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
