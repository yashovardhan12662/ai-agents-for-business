from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntityNotFoundError
from app.core.security import sanitize_untrusted_text
from app.database.types import point_wkt
from app.models.disasters import AffectedArea, Disaster, ReliefCamp
from app.services.audit_service import record_audit_log
from app.services.external_adapters import weather_adapter
from app.services.realtime import event_hub


async def get_disaster_status(
    db: AsyncSession,
    disaster_id: Optional[str] = None,
    disaster_type: Optional[str] = None,
    region: Optional[str] = None,
) -> List[Dict[str, Any]]:
    stmt = select(Disaster)
    if disaster_id:
        stmt = stmt.where(Disaster.id == disaster_id)
    if disaster_type:
        stmt = stmt.where(Disaster.disaster_type.ilike(f"%{disaster_type}%"))
    if region:
        stmt = stmt.where(Disaster.region.ilike(f"%{region}%"))
    stmt = stmt.order_by(Disaster.last_updated.desc())

    disasters = list((await db.execute(stmt)).scalars().all())
    results: List[Dict[str, Any]] = []
    for d in disasters:
        areas_res = await db.execute(select(AffectedArea.name).where(AffectedArea.disaster_id == d.id))
        area_names = list(areas_res.scalars().all())
        results.append(
            {
                "disaster_id": d.id,
                "title": d.title,
                "disaster_type": d.disaster_type,
                "severity": d.severity,
                "affected_regions": area_names or [d.region],
                "affected_population": d.affected_population,
                "status": d.status,
                "risk_score": d.risk_score,
                "latitude": d.latitude,
                "longitude": d.longitude,
                "description": d.description,
                "source": d.source,
                "is_simulated": d.is_simulated,
                "data_freshness": d.data_freshness.isoformat(),
                "last_updated": d.last_updated.isoformat(),
            }
        )
    return results


async def register_disaster(
    db: AsyncSession,
    disaster_type: str,
    location: Dict[str, Any],
    severity: str,
    description: str,
    source: str,
    affected_population: int = 5000,
    is_simulated: bool = True,
    actor_id: str = "system",
    actor_role: str = "emergency_manager",
) -> Dict[str, Any]:
    lat = float(location.get("latitude", 17.3850))
    lon = float(location.get("longitude", 78.4867))
    region = sanitize_untrusted_text(str(location.get("region", "Hyderabad Metropolitan Region")), 120)
    title = sanitize_untrusted_text(str(location.get("title", f"{region} {disaster_type.title()} Emergency")), 180)
    safe_desc = sanitize_untrusted_text(description, 1500)
    safe_source = sanitize_untrusted_text(source, 120)

    severity_scores = {"low": 30.0, "moderate": 55.0, "high": 78.0, "critical": 92.0}
    now = datetime.now(timezone.utc)
    disaster = Disaster(
        title=title,
        disaster_type=disaster_type.lower(),
        severity=severity.lower(),
        status="active",
        region=region,
        description=safe_desc,
        source=safe_source,
        latitude=lat,
        longitude=lon,
        geom=point_wkt(lon, lat),
        affected_population=affected_population,
        risk_score=severity_scores.get(severity.lower(), 65.0),
        is_simulated=is_simulated,
        data_freshness=now,
        last_updated=now,
    )
    db.add(disaster)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="disaster.registered",
        resource_type="disaster",
        resource_id=disaster.id,
        details={"type": disaster.disaster_type, "severity": disaster.severity, "region": region, "is_simulated": is_simulated},
    )
    await event_hub.publish(
        "disaster.detected",
        {
            "disaster_id": disaster.id,
            "title": disaster.title,
            "disaster_type": disaster.disaster_type,
            "severity": disaster.severity,
            "region": region,
            "latitude": lat,
            "longitude": lon,
            "is_simulated": is_simulated,
        },
    )
    return {
        "disaster_id": disaster.id,
        "registration_status": "registered",
        "severity": disaster.severity,
        "region": disaster.region,
        "is_simulated": disaster.is_simulated,
    }


async def get_affected_areas(
    db: AsyncSession,
    disaster_id: Optional[str] = None,
    geographic_boundary: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    stmt = select(AffectedArea)
    if disaster_id:
        stmt = stmt.where(AffectedArea.disaster_id == disaster_id)
    areas = list((await db.execute(stmt)).scalars().all())

    if geographic_boundary:
        min_lat = geographic_boundary.get("min_lat", -90.0)
        max_lat = geographic_boundary.get("max_lat", 90.0)
        min_lon = geographic_boundary.get("min_lon", -180.0)
        max_lon = geographic_boundary.get("max_lon", 180.0)
        areas = [
            a for a in areas if min_lat <= a.centroid_lat <= max_lat and min_lon <= a.centroid_lon <= max_lon
        ]

    return [
        {
            "affected_area_id": a.id,
            "disaster_id": a.disaster_id,
            "name": a.name,
            "coordinates": {
                "latitude": a.centroid_lat,
                "longitude": a.centroid_lon,
                "geojson": a.boundary_geojson,
            },
            "population": a.population,
            "risk_level": a.risk_level,
            "accessible_shelters": a.accessible_shelters,
            "water_level_m": a.water_level_m,
            "road_closures": a.road_closures,
            "is_simulated": a.is_simulated,
        }
        for a in areas
    ]


async def assess_disaster_risk(db: AsyncSession, disaster_id: str) -> Dict[str, Any]:
    disaster = (await db.execute(select(Disaster).where(Disaster.id == disaster_id))).scalar_one_or_none()
    if not disaster:
        raise EntityNotFoundError("Disaster", disaster_id)

    areas = list((await db.execute(select(AffectedArea).where(AffectedArea.disaster_id == disaster_id))).scalars().all())
    camps = list((await db.execute(select(ReliefCamp).where(ReliefCamp.disaster_id == disaster_id))).scalars().all())
    alerts = await weather_adapter.get_alerts(disaster.latitude, disaster.longitude, 30.0)
    forecast = await weather_adapter.get_forecast(disaster.latitude, disaster.longitude, 12)

    max_rain = max((f["rainfall"] for f in forecast), default=0.0)
    total_pop = sum(a.population for a in areas) or disaster.affected_population
    total_closures = sum(len(a.road_closures or []) for a in areas)
    max_water = max((a.water_level_m for a in areas), default=0.5)

    pop_score = min(30.0, (total_pop / 50000.0) * 30.0)
    weather_score = min(30.0, (max_rain / 40.0) * 30.0)
    infra_score = min(25.0, total_closures * 8.0 + max_water * 6.0)
    camp_pressure = min(15.0, len(camps) * 4.0)

    risk_score = round(min(99.0, pop_score + weather_score + infra_score + camp_pressure), 1)
    severity = "critical" if risk_score >= 80 else "high" if risk_score >= 60 else "moderate" if risk_score >= 35 else "low"

    disaster.risk_score = risk_score
    disaster.severity = severity
    disaster.data_freshness = datetime.now(timezone.utc)
    await db.flush()

    await event_hub.publish(
        "disaster.updated",
        {
            "disaster_id": disaster.id,
            "risk_score": risk_score,
            "severity": severity,
            "affected_population": total_pop,
        },
    )

    return {
        "disaster_id": disaster.id,
        "risk_score": risk_score,
        "severity": severity,
        "confidence": 0.82 if not disaster.is_simulated else 0.78,
        "contributing_factors": [
            {"factor": "population_exposure", "value": total_pop, "weight_score": round(pop_score, 1)},
            {"factor": "peak_rainfall_mm_hr", "value": max_rain, "weight_score": round(weather_score, 1)},
            {"factor": "infrastructure_closures_and_water_level", "closures": total_closures, "water_level_m": max_water, "weight_score": round(infra_score, 1)},
            {"factor": "active_weather_alerts", "count": len(alerts), "weight_score": round(camp_pressure, 1)},
        ],
        "recommended_actions": [
            "Prioritize potable water, ORS/medical kits, and ready-to-eat meals for high-occupancy camps.",
            "Pre-stage high-clearance relief trucks at unaffected northern and eastern depots.",
            "Verify road clearance on Musi river crossings before dispatching heavy vehicles.",
        ],
        "data_freshness": disaster.data_freshness.isoformat(),
        "is_simulated": disaster.is_simulated,
    }


async def get_weather_alerts_service(latitude: float, longitude: float, radius_km: float = 35.0) -> List[Dict[str, Any]]:
    alerts = await weather_adapter.get_alerts(latitude, longitude, radius_km)
    if alerts:
        await event_hub.publish(
            "weather.alert",
            {
                "latitude": latitude,
                "longitude": longitude,
                "radius_km": radius_km,
                "alerts_count": len(alerts),
                "top_severity": alerts[0]["severity"],
                "is_simulated": alerts[0]["is_simulated"],
            },
        )
    return [
        {
            **a,
            "start_time": a["start_time"].isoformat(),
            "expiry_time": a["expiry_time"].isoformat(),
            "data_freshness": a["data_freshness"].isoformat(),
        }
        for a in alerts
    ]


async def get_weather_forecast_service(latitude: float, longitude: float, forecast_hours: int = 24) -> List[Dict[str, Any]]:
    points = await weather_adapter.get_forecast(latitude, longitude, forecast_hours)
    return [{**p, "forecast_timestamp": p["forecast_timestamp"].isoformat()} for p in points]


async def list_relief_camps(db: AsyncSession, disaster_id: Optional[str] = None) -> List[Dict[str, Any]]:
    stmt = select(ReliefCamp)
    if disaster_id:
        stmt = stmt.where(ReliefCamp.disaster_id == disaster_id)
    camps = list((await db.execute(stmt.order_by(ReliefCamp.priority_level.asc()))).scalars().all())
    return [
        {
            "camp_id": c.id,
            "disaster_id": c.disaster_id,
            "affected_area_id": c.affected_area_id,
            "name": c.name,
            "address": c.address,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "capacity": c.capacity,
            "current_occupancy": c.current_occupancy,
            "priority_level": c.priority_level,
            "status": c.status,
            "camp_type": c.camp_type,
            "contact_name": c.contact_name,
            "is_simulated": c.is_simulated,
        }
        for c in camps
    ]
