import React, { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Layers, Navigation, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "@/components/ui/primitives";

export function LiveMapPage() {
  const { lastEventTick } = useAuth();
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);

  const [mapData, setMapData] = useState<any | null>(null);
  const [selectedDisaster, setSelectedDisaster] = useState<string>("");
  const [selectedItem, setSelectedItem] = useState<any | null>(null);
  const [layers, setLayers] = useState({
    areas: true,
    camps: true,
    hospitals: true,
    warehouses: true,
    suppliers: true,
    vehicles: true,
    routes: true,
    closures: true,
  });

  const loadMapData = async () => {
    const q = selectedDisaster ? `?disaster_id=${selectedDisaster}` : "";
    const data = await api.get(`/dashboard/map${q}`);
    setMapData(data);
  };

  useEffect(() => {
    loadMapData();
  }, [selectedDisaster, lastEventTick]);

  // Initialize MapLibre GL map
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "&copy; OpenStreetMap contributors",
          },
        },
        layers: [
          {
            id: "osm-dark-base",
            type: "raster",
            source: "osm",
            paint: {
              "raster-brightness-max": 0.45,
              "raster-saturation": -0.55,
              "raster-contrast": 0.25,
            },
          },
        ],
      },
      center: [78.498, 17.385],
      zoom: 11.2,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Render GeoJSON polygons, route lines, and interactive DOM markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapData) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const addMarker = (lon: number, lat: number, color: string, label: string, payload: any) => {
      const el = document.createElement("button");
      el.type = "button";
      el.title = label;
      el.style.width = "16px";
      el.style.height = "16px";
      el.style.borderRadius = "9999px";
      el.style.backgroundColor = color;
      el.style.border = "2px solid #0f172a";
      el.style.boxShadow = `0 0 10px ${color}`;
      el.style.cursor = "pointer";
      el.onclick = () => setSelectedItem(payload);
      const marker = new maplibregl.Marker({ element: el }).setLngLat([lon, lat]).addTo(map);
      markersRef.current.push(marker);
    };

    const syncGeoLayers = () => {
      // Affected area polygons
      const areaFeatures = layers.areas
        ? (mapData.affected_areas || []).map((a: any) => ({
            type: "Feature",
            properties: { name: a.name, risk: a.risk_level },
            geometry: a.geojson,
          }))
        : [];

      const routeFeatures = layers.routes
        ? (mapData.routes || []).map((r: any) => ({
            type: "Feature",
            properties: { status: r.status, origin: r.origin_label, dest: r.destination_label },
            geometry: r.geojson,
          }))
        : [];

      const upsertSource = (id: string, data: any) => {
        const src = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
        if (src) {
          src.setData(data);
        } else {
          map.addSource(id, { type: "geojson", data });
        }
      };

      upsertSource("resq-areas", { type: "FeatureCollection", features: areaFeatures });
      if (!map.getLayer("resq-areas-fill")) {
        map.addLayer({
          id: "resq-areas-fill",
          type: "fill",
          source: "resq-areas",
          paint: {
            "fill-color": ["match", ["get", "risk"], "critical", "#ef4444", "high", "#f59e0b", "#38bdf8"],
            "fill-opacity": 0.24,
          },
        });
        map.addLayer({
          id: "resq-areas-line",
          type: "line",
          source: "resq-areas",
          paint: { "line-color": "#f87171", "line-width": 2 },
        });
      }

      upsertSource("resq-routes", { type: "FeatureCollection", features: routeFeatures });
      if (!map.getLayer("resq-routes-line")) {
        map.addLayer({
          id: "resq-routes-line",
          type: "line",
          source: "resq-routes",
          paint: {
            "line-color": ["match", ["get", "status"], "blocked", "#ef4444", "alternative", "#a855f7", "#22d3ee"],
            "line-width": 3.5,
            "line-dasharray": [2, 1],
          },
        });
      }
    };

    if (map.isStyleLoaded()) {
      syncGeoLayers();
    } else {
      map.once("load", syncGeoLayers);
    }

    (mapData.disasters || []).forEach((d: any) =>
      addMarker(d.longitude, d.latitude, "#f43f5e", `Disaster: ${d.title}`, { kind: "Disaster", ...d })
    );
    if (layers.camps) {
      (mapData.relief_camps || []).forEach((c: any) =>
        addMarker(c.longitude, c.latitude, "#22c55e", `Camp: ${c.name}`, { kind: "Relief Camp", ...c })
      );
    }
    if (layers.hospitals) {
      (mapData.hospitals || []).forEach((h: any) =>
        addMarker(h.lon, h.lat, "#ec4899", `Hospital: ${h.name}`, { kind: "Hospital", ...h })
      );
    }
    if (layers.warehouses) {
      (mapData.warehouses || []).forEach((w: any) =>
        addMarker(w.longitude, w.latitude, "#38bdf8", `Warehouse: ${w.name}`, { kind: "Warehouse", ...w })
      );
    }
    if (layers.suppliers) {
      (mapData.suppliers || []).forEach((s: any) =>
        addMarker(s.longitude, s.latitude, "#818cf8", `Supplier: ${s.name}`, { kind: "Supplier", ...s })
      );
    }
    if (layers.vehicles) {
      (mapData.vehicles || []).forEach((v: any) =>
        addMarker(v.longitude, v.latitude, v.status === "delayed" ? "#f59e0b" : "#facc15", `Vehicle: ${v.callsign}`, { kind: "Vehicle", ...v })
      );
    }
    if (layers.closures) {
      (mapData.road_closures || []).forEach((rc: any) =>
        addMarker(rc.longitude, rc.latitude, "#ef4444", `Road Closed: ${rc.road_name}`, { kind: "Road Blockage", ...rc })
      );
    }
  }, [mapData, layers]);

  const handleTickGps = async () => {
    await api.post("/simulation/tick");
    await loadMapData();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Live Emergency Map (Hyderabad Command)</h1>
          <p className="text-sm text-slate-400">
            Click any marker to inspect details. Flood zones, warehouses, vehicles, and road blockages reflect simulated demo data.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select className="w-56" value={selectedDisaster} onChange={(e) => setSelectedDisaster(e.target.value)}>
            <option value="">All Active Emergencies</option>
            {(mapData?.disasters || []).map((d: any) => (
              <option key={d.id} value={d.id}>{d.title}</option>
            ))}
          </Select>
          <Button size="sm" variant="secondary" onClick={handleTickGps}><Navigation className="h-3.5 w-3.5" /> Tick GPS</Button>
          <Button size="sm" variant="secondary" onClick={loadMapData}><RefreshCw className="h-3.5 w-3.5" /></Button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <Card className="lg:col-span-3 overflow-hidden">
          <div ref={mapContainerRef} className="h-[560px] w-full bg-slate-900" />
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2"><Layers className="h-4 w-4 text-sky-400" /> Map Layers</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {[
                { key: "areas", label: "Flood Affected Polygons", color: "bg-rose-500" },
                { key: "camps", label: "Relief Camps", color: "bg-emerald-500" },
                { key: "hospitals", label: "Hospitals", color: "bg-pink-500" },
                { key: "warehouses", label: "Warehouses", color: "bg-sky-400" },
                { key: "suppliers", label: "Regional Suppliers", color: "bg-indigo-400" },
                { key: "vehicles", label: "GPS Vehicles", color: "bg-yellow-400" },
                { key: "routes", label: "Planned & Alt Routes", color: "bg-cyan-400" },
                { key: "closures", label: "Blocked Roads", color: "bg-red-500" },
              ].map((item) => (
                <label key={item.key} className="flex items-center justify-between cursor-pointer py-0.5">
                  <span className="flex items-center gap-2">
                    <span className={`h-2.5 w-2.5 rounded-full ${item.color}`} />
                    {item.label}
                  </span>
                  <input
                    type="checkbox"
                    checked={(layers as any)[item.key]}
                    onChange={(e) => setLayers({ ...layers, [item.key]: e.target.checked })}
                  />
                </label>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Selected Entity Inspector</CardTitle>
            </CardHeader>
            <CardContent className="text-xs space-y-2">
              {selectedItem ? (
                <>
                  <Badge className="bg-sky-500/20 text-sky-300 border-sky-500/30">{selectedItem.kind}</Badge>
                  <div className="font-semibold text-sm text-slate-100">
                    {selectedItem.name || selectedItem.title || selectedItem.callsign || selectedItem.road_name}
                  </div>
                  <pre className="max-h-60 overflow-auto rounded bg-slate-950 p-2 text-[11px] text-slate-300 border border-slate-800">
                    {JSON.stringify(selectedItem, null, 2)}
                  </pre>
                </>
              ) : (
                <div className="text-slate-400">Click any map marker to inspect coordinates, status, and simulated/verified telemetry.</div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
