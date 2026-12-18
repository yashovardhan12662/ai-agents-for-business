import asyncio
from datetime import datetime, timedelta, timezone
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.core.security import sanitize_untrusted_text, wrap_untrusted_data
from app.optimization.geo import haversine_km, polyline_intersects_hazard

logger = logging.getLogger("resqgrid.adapters")


async def _get_json_with_retry(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    settings = get_settings()
    timeout = settings.EXTERNAL_API_TIMEOUT_SECONDS
    max_retries = settings.EXTERNAL_API_MAX_RETRIES
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(0.35 * (2**attempt))
    raise RuntimeError(f"External HTTP request failed for {url}: {last_exc}")


class WeatherAdapter:
    """Open-Meteo weather adapter with deterministic Hyderabad monsoon simulation fallback."""

    async def get_forecast(self, latitude: float, longitude: float, forecast_hours: int = 24) -> List[Dict[str, Any]]:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        hours = max(1, min(72, forecast_hours))

        if settings.USE_EXTERNAL_WEATHER_API:
            try:
                data = await _get_json_with_retry(
                    f"{settings.OPEN_METEO_BASE_URL}/forecast",
                    {
                        "latitude": latitude,
                        "longitude": longitude,
                        "hourly": "precipitation,temperature_2m,wind_speed_10m",
                        "forecast_days": max(1, math.ceil(hours / 24)),
                        "timezone": "UTC",
                    },
                )
                hourly = data.get("hourly", {})
                times = hourly.get("time", [])[:hours]
                rains = hourly.get("precipitation", [])[:hours]
                temps = hourly.get("temperature_2m", [])[:hours]
                winds = hourly.get("wind_speed_10m", [])[:hours]
                points: List[Dict[str, Any]] = []
                for idx, ts in enumerate(times):
                    points.append(
                        {
                            "rainfall": float(rains[idx]) if idx < len(rains) else 0.0,
                            "temperature": float(temps[idx]) if idx < len(temps) else 28.0,
                            "wind_speed": float(winds[idx]) if idx < len(winds) else 15.0,
                            "forecast_timestamp": datetime.fromisoformat(ts.replace("Z", "+00:00")).replace(tzinfo=timezone.utc),
                            "source": "open-meteo-api",
                            "is_simulated": False,
                        }
                    )
                if points:
                    return points
            except Exception as exc:
                logger.warning("Open-Meteo unavailable (%s); using simulated Hyderabad monsoon fallback.", exc)

        # Clearly labeled simulated forecast fallback
        points = []
        for h in range(hours):
            ts = now + timedelta(hours=h)
            # Simulated heavy monsoon cell peaking early around Hyderabad coordinates
            wave = max(0.0, math.sin((h + 2) / 5.0))
            rain = round(14.5 + 28.0 * wave if h < 18 else 6.0 + 10.0 * wave, 1)
            temp = round(25.4 + 2.8 * math.cos(h / 4.0), 1)
            wind = round(24.0 + 16.0 * wave, 1)
            points.append(
                {
                    "rainfall": rain,
                    "temperature": temp,
                    "wind_speed": wind,
                    "forecast_timestamp": ts,
                    "source": "simulated_open_meteo_fallback",
                    "is_simulated": True,
                }
            )
        return points

    async def get_alerts(self, latitude: float, longitude: float, radius_km: float) -> List[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        forecast = await self.get_forecast(latitude, longitude, forecast_hours=12)
        max_rain = max((p["rainfall"] for p in forecast), default=0.0)
        max_wind = max((p["wind_speed"] for p in forecast), default=0.0)
        is_sim = all(p["is_simulated"] for p in forecast)
        alerts: List[Dict[str, Any]] = []

        if max_rain >= 20.0 or is_sim:
            alerts.append(
                {
                    "alert_type": "urban_flash_flood_warning",
                    "severity": "critical" if max_rain >= 32.0 else "high",
                    "description": sanitize_untrusted_text(
                        f"Simulated heavy monsoon rainfall ({max_rain:.1f} mm/hr peak) within {radius_km:.0f} km of "
                        f"({latitude:.4f}, {longitude:.4f}). Musi basin low-lying causeways at inundation risk."
                    ),
                    "start_time": now - timedelta(hours=1),
                    "expiry_time": now + timedelta(hours=18),
                    "source": "simulated_imd_open_meteo_adapter" if is_sim else "open-meteo-derived",
                    "is_simulated": is_sim,
                    "data_freshness": now,
                }
            )
        if max_wind >= 30.0:
            alerts.append(
                {
                    "alert_type": "high_wind_squall_advisory",
                    "severity": "moderate",
                    "description": sanitize_untrusted_text(
                        f"Gusts reaching {max_wind:.1f} km/h may slow high-profile relief trucks on Outer Ring Road."
                    ),
                    "start_time": now,
                    "expiry_time": now + timedelta(hours=10),
                    "source": "simulated_imd_open_meteo_adapter" if is_sim else "open-meteo-derived",
                    "is_simulated": is_sim,
                    "data_freshness": now,
                }
            )
        return alerts


class RoutingAdapter:
    """OSRM / GraphHopper routing adapter with hazard-aware detour generation."""

    async def compute_routes(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
        vehicle_type: str = "heavy_truck",
        hazard_zones: Optional[List[Dict[str, Any]]] = None,
        road_closures: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        settings = get_settings()
        hazards = hazard_zones or []
        closures = road_closures or []
        now = datetime.now(timezone.utc)

        speed_factor = 32.0 if vehicle_type == "heavy_truck" else 38.0
        candidates: List[Dict[str, Any]] = []

        if settings.USE_EXTERNAL_ROUTING_API:
            try:
                url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
                data = await _get_json_with_retry(
                    url,
                    {"overview": "full", "geometries": "geojson", "alternatives": "true"},
                )
                for idx, route in enumerate(data.get("routes", [])[:3]):
                    coords = route.get("geometry", {}).get("coordinates", [])
                    dist_km = round(route.get("distance", 0.0) / 1000.0, 2)
                    dur_min = round(route.get("duration", 0.0) / 60.0, 1)
                    candidates.append(
                        self._evaluate_candidate(
                            coords=coords,
                            dist_km=dist_km,
                            dur_min=dur_min,
                            hazards=hazards,
                            closures=closures,
                            now=now,
                            is_simulated=False,
                            is_alternative=idx > 0,
                        )
                    )
                if candidates:
                    candidates.sort(key=lambda r: (len(r["road_closures"]), len(r["known_hazards"]), r["estimated_duration"]))
                    return candidates
            except Exception as exc:
                logger.warning("OSRM API unavailable (%s); falling back to simulated road corridor planner.", exc)

        # Deterministic spatial road-corridor candidates (direct + northern/southern arterial detours)
        base_km = haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
        mid_lat = (origin_lat + dest_lat) / 2.0
        mid_lon = (origin_lon + dest_lon) / 2.0
        dlat = dest_lat - origin_lat
        dlon = dest_lon - origin_lon
        norm = max(1e-5, math.hypot(dlat, dlon))
        # Perpendicular unit offset (~2.2 km arterial ring detour)
        perp_lat = (-dlon / norm) * 0.022
        perp_lon = (dlat / norm) * 0.022

        corridors = [
            (
                "primary_arterial",
                [
                    [origin_lon, origin_lat],
                    [origin_lon + dlon * 0.35 + perp_lon * 0.15, origin_lat + dlat * 0.35 + perp_lat * 0.15],
                    [origin_lon + dlon * 0.70 - perp_lon * 0.10, origin_lat + dlat * 0.70 - perp_lat * 0.10],
                    [dest_lon, dest_lat],
                ],
                1.24,
                False,
            ),
            (
                "orr_bypass_north",
                [
                    [origin_lon, origin_lat],
                    [mid_lon + perp_lon * 1.4, mid_lat + perp_lat * 1.4],
                    [origin_lon + dlon * 0.8 + perp_lon * 0.7, origin_lat + dlat * 0.8 + perp_lat * 0.7],
                    [dest_lon, dest_lat],
                ],
                1.42,
                True,
            ),
            (
                "inner_bypass_south",
                [
                    [origin_lon, origin_lat],
                    [mid_lon - perp_lon * 1.5, mid_lat - perp_lat * 1.5],
                    [origin_lon + dlon * 0.82 - perp_lon * 0.7, origin_lat + dlat * 0.82 - perp_lat * 0.7],
                    [dest_lon, dest_lat],
                ],
                1.48,
                True,
            ),
        ]

        for label, coords, detour_mult, is_alt in corridors:
            dist_km = round(max(1.2, base_km * detour_mult), 2)
            dur_min = round((dist_km / speed_factor) * 60.0 + (6.0 if is_alt else 3.0), 1)
            cand = self._evaluate_candidate(
                coords=coords,
                dist_km=dist_km,
                dur_min=dur_min,
                hazards=hazards,
                closures=closures,
                now=now,
                is_simulated=True,
                is_alternative=is_alt,
                corridor_label=label,
            )
            candidates.append(cand)

        candidates.sort(key=lambda r: (len(r["road_closures"]), len(r["known_hazards"]), r["estimated_duration"]))
        return candidates

    def _evaluate_candidate(
        self,
        coords: List[List[float]],
        dist_km: float,
        dur_min: float,
        hazards: List[Dict[str, Any]],
        closures: List[Dict[str, Any]],
        now: datetime,
        is_simulated: bool,
        is_alternative: bool,
        corridor_label: str = "osrm_route",
    ) -> Dict[str, Any]:
        tuple_coords = [(c[0], c[1]) for c in coords]
        hit_hazards: List[Dict[str, Any]] = []
        hit_closures: List[Dict[str, Any]] = []

        for hz in hazards:
            hlat = float(hz.get("latitude", 0.0))
            hlon = float(hz.get("longitude", 0.0))
            hrad = float(hz.get("radius_km", 1.2))
            if polyline_intersects_hazard(tuple_coords, hlat, hlon, hrad):
                hit_hazards.append(hz)

        for cl in closures:
            clat = float(cl.get("latitude", 0.0))
            clon = float(cl.get("longitude", 0.0))
            crad = float(cl.get("radius_km", 0.8))
            if polyline_intersects_hazard(tuple_coords, clat, clon, crad):
                hit_closures.append(cl)

        # Penalize ETA if traversing known hazard zones
        adjusted_dur = round(dur_min + len(hit_hazards) * 14.0 + len(hit_closures) * 45.0, 1)
        # Never mark a route 100% safe based on incomplete external feeds
        confidence = max(0.25, min(0.88, 0.86 - 0.16 * len(hit_hazards) - 0.35 * len(hit_closures) - (0.06 if is_simulated else 0.0)))
        return {
            "corridor_label": corridor_label,
            "route_geometry": {"type": "LineString", "coordinates": coords},
            "distance_km": dist_km,
            "estimated_duration": adjusted_dur,
            "known_hazards": hit_hazards,
            "road_closures": hit_closures,
            "data_freshness": now,
            "route_confidence": round(confidence, 2),
            "verification_required": True,
            "safety_disclaimer": (
                "Candidate route computed with current hazard reports; field scout/police clearance verification is "
                "required before dispatch. Never assume unverified roads are flood-free."
            ),
            "is_alternative": is_alternative,
            "is_simulated": is_simulated,
        }


class OSMAdapter:
    """OpenStreetMap Overpass adapter with untrusted payload wrapping and simulated fallback."""

    async def get_local_hospitals_and_roads(self, latitude: float, longitude: float, radius_m: int = 5000) -> Dict[str, Any]:
        settings = get_settings()
        if settings.USE_EXTERNAL_OSM_API:
            try:
                query = f'[out:json][timeout:6];node["amenity"="hospital"](around:{radius_m},{latitude},{longitude});out 10;'
                data = await _get_json_with_retry(settings.OSM_OVERPASS_URL, {"data": query})
                return wrap_untrusted_data("osm_overpass", data.get("elements", []))
            except Exception as exc:
                logger.warning("OSM Overpass unavailable (%s); returning simulated Hyderabad facilities.", exc)

        return wrap_untrusted_data(
            "simulated_osm_hyderabad",
            [
                {"name": "Osmania General Hospital (Simulated Marker)", "lat": 17.3753, "lon": 78.4744, "type": "hospital", "is_simulated": True},
                {"name": "Gandhi Hospital Secunderabad (Simulated Marker)", "lat": 17.4241, "lon": 78.5037, "type": "hospital", "is_simulated": True},
                {"name": "NIMS Panjagutta (Simulated Marker)", "lat": 17.4216, "lon": 78.4526, "type": "hospital", "is_simulated": True},
            ],
        )


weather_adapter = WeatherAdapter()
routing_adapter = RoutingAdapter()
osm_adapter = OSMAdapter()
