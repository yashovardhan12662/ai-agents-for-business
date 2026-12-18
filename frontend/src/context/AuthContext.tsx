import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { api, getStoredToken, setStoredToken } from "@/lib/api";

export interface UserSession {
  id: string;
  email: string;
  full_name: string;
  role_name: string;
  organization: string;
  permissions: string[];
}

export interface LiveEvent {
  event: string;
  timestamp: string;
  payload: Record<string, any>;
}

interface AuthContextValue {
  user: UserSession | null;
  token: string | null;
  wsConnected: boolean;
  events: LiveEvent[];
  lastEventTick: number;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [user, setUser] = useState<UserSession | null>(() => {
    const raw = localStorage.getItem("resqgrid_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [wsConnected, setWsConnected] = useState(false);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [lastEventTick, setLastEventTick] = useState(0);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!token) {
      wsRef.current?.close();
      setWsConnected(false);
      return;
    }

    const wsUrl =
      import.meta.env.VITE_WS_URL ||
      (import.meta.env.PROD
        ? `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/events`
        : "ws://localhost:8000/ws/events");
    let closed = false;
    let timer: number | undefined;
    let retryDelayMs = 2000;

    const connect = () => {
      if (closed) return;
      try {
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;
        ws.onopen = () => {
          setWsConnected(true);
          retryDelayMs = 2000;
        };
        ws.onmessage = (msg) => {
          try {
            const parsed = JSON.parse(msg.data);
            if (parsed.event && parsed.event !== "pong") {
              setEvents((prev) => [parsed, ...prev].slice(0, 50));
              setLastEventTick((t) => t + 1);
            }
          } catch {
            // ignore malformed ws message
          }
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (!closed) {
            const delay = retryDelayMs;
            retryDelayMs = Math.min(retryDelayMs * 2, 30000);
            timer = window.setTimeout(connect, delay);
          }
        };
        ws.onerror = () => ws.close();
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      closed = true;
      if (timer) window.clearTimeout(timer);
      wsRef.current?.close();
    };
  }, [token]);

  const login = async (email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: UserSession }>("/auth/login", {
      email,
      password,
    });
    setStoredToken(res.access_token);
    localStorage.setItem("resqgrid_user", JSON.stringify(res.user));
    setToken(res.access_token);
    setUser(res.user);
  };

  const logout = () => {
    setStoredToken(null);
    localStorage.removeItem("resqgrid_user");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, wsConnected, events, lastEventTick, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
