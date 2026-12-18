from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntityNotFoundError
from app.core.security import sanitize_untrusted_text
from app.database.types import point_wkt
from app.models.disasters import AffectedArea
from app.models.logistics import Delivery, Route, Vehicle, VehicleLocation
from app.services.audit_service import record_audit_log
from app.services.external_adapters import routing_adapter
from app.services.realtime import event_hub


async def _collect_known_hazards_and_closures(db: AsyncSession, disaster_id: Optional[str] = None) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    stmt = select(AffectedArea)
    if disaster_id:
        stmt = stmt.where(AffectedArea.disaster_id == disaster_id)
    areas = list((await db.execute(stmt)).scalars().all())
    hazards: List[Dict[str, Any]] = []
    closures: List[Dict[str, Any]] = []
    for a in areas:
        if a.risk_level in ("critical", "high"):
            hazards.append(
                {
                    "area_id": a.id,
                    "name": a.name,
                    "risk_level": a.risk_level,
                    "latitude": a.centroid_lat,
                    "longitude": a.centroid_lon,
                    "radius_km": 1.6 if a.risk_level == "critical" else 1.0,
                    "water_level_m": a.water_level_m,
                }
            )
        for rc in (a.road_closures or []):
            closures.append(rc)
    return hazards, closures


async def find_safe_routes(
    db: AsyncSession,
    origin: Dict[str, Any],
    destination: Dict[str, Any],
    vehicle_type: str = "heavy_truck",
    hazard_zones: Optional[List[Dict[str, Any]]] = None,
    road_closures: Optional[List[Dict[str, Any]]] = None,
    disaster_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    o_lat = float(origin["latitude"])
    o_lon = float(origin["longitude"])
    d_lat = float(destination["latitude"])
    d_lon = float(destination["longitude"])
    o_label = str(origin.get("label", f"{o_lat:.4f},{o_lon:.4f}"))
    d_label = str(destination.get("label", f"{d_lat:.4f},{d_lon:.4f}"))

    db_hazards, db_closures = await _collect_known_hazards_and_closures(db, disaster_id)
    all_hazards = (hazard_zones or []) + db_hazards
    all_closures = (road_closures or []) + db_closures

    candidates = await routing_adapter.compute_routes(
        origin_lat=o_lat,
        origin_lon=o_lon,
        dest_lat=d_lat,
        dest_lon=d_lon,
        vehicle_type=vehicle_type,
        hazard_zones=all_hazards,
        road_closures=all_closures,
    )

    saved_routes: List[Dict[str, Any]] = []
    for idx, c in enumerate(candidates):
        coords = c["route_geometry"]["coordinates"]
        linestring_wkt = "SRID=4326;LINESTRING(" + ", ".join(f"{pt[0]:.6f} {pt[1]:.6f}" for pt in coords) + ")"
        rte = Route(
            disaster_id=disaster_id,
            origin_label=o_label,
            destination_label=d_label,
            origin_lat=o_lat,
            origin_lon=o_lon,
            dest_lat=d_lat,
            dest_lon=d_lon,
            distance_km=c["distance_km"],
            estimated_duration_min=c["estimated_duration"],
            route_geojson=c["route_geometry"],
            route_geom=linestring_wkt,
            known_hazards=c["known_hazards"],
            road_closures=c["road_closures"],
            route_confidence=c["route_confidence"],
            verification_required=True,
            status="planned" if idx == 0 else "alternative",
            is_alternative=c["is_alternative"],
            is_simulated=c["is_simulated"],
            data_freshness=c["data_freshness"],
        )
        db.add(rte)
        await db.flush()
        saved_routes.append(
            {
                "route_id": rte.id,
                "corridor_label": c["corridor_label"],
                "origin": {"label": o_label, "latitude": o_lat, "longitude": o_lon},
                "destination": {"label": d_label, "latitude": d_lat, "longitude": d_lon},
                "route_geometry": c["route_geometry"],
                "distance_km": c["distance_km"],
                "estimated_duration": c["estimated_duration"],
                "known_hazards": c["known_hazards"],
                "road_closures": c["road_closures"],
                "data_freshness": c["data_freshness"].isoformat(),
                "route_confidence": c["route_confidence"],
                "verification_required": True,
                "safety_disclaimer": c["safety_disclaimer"],
                "is_alternative": c["is_alternative"],
                "is_simulated": c["is_simulated"],
            }
        )

    if saved_routes:
        await event_hub.publish(
            "route.updated",
            {
                "route_id": saved_routes[0]["route_id"],
                "origin": o_label,
                "destination": d_label,
                "distance_km": saved_routes[0]["distance_km"],
                "route_confidence": saved_routes[0]["route_confidence"],
            },
        )
    return saved_routes


async def recalculate_route(
    db: AsyncSession,
    vehicle_id: str,
    current_location: Dict[str, float],
    destination: Dict[str, Any],
    updated_hazards: Optional[List[Dict[str, Any]]] = None,
    reason: str = "Updated road blockage / flood hazard detected",
) -> Dict[str, Any]:
    veh = (await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))).scalar_one_or_none()
    if not veh:
        raise EntityNotFoundError("Vehicle", vehicle_id)

    hazards = updated_hazards or []
    closures = [h for h in hazards if h.get("type") == "road_closure" or h.get("blocked")]
    non_blocking_hazards = [h for h in hazards if h not in closures]

    alternatives = await find_safe_routes(
        db,
        origin={"label": f"Vehicle {veh.callsign} GPS", **current_location},
        destination=destination,
        vehicle_type=veh.vehicle_type,
        hazard_zones=non_blocking_hazards,
        road_closures=closures,
    )

    # Update latest active delivery route if one exists for this vehicle
    active_del = (
        await db.execute(
            select(Delivery)
            .where(Delivery.vehicle_id == vehicle_id, Delivery.status.in_(["dispatched", "in_transit", "delayed"]))
            .order_by(Delivery.created_at.desc())
        )
    ).scalars().first()

    best_route = alternatives[0] if alternatives else None
    eta = datetime.now(timezone.utc) + timedelta(minutes=float(best_route["estimated_duration"]) if best_route else 45.0)
    if active_del and best_route:
        active_del.route_id = best_route["route_id"]
        active_del.eta = eta
        await db.flush()

    await event_hub.publish(
        "route.updated",
        {
            "vehicle_id": vehicle_id,
            "callsign": veh.callsign,
            "reason": sanitize_untrusted_text(reason, 200),
            "best_route_id": best_route["route_id"] if best_route else None,
            "updated_eta": eta.isoformat(),
        },
    )
    return {
        "vehicle_id": vehicle_id,
        "alternative_routes": alternatives,
        "updated_eta": eta.isoformat(),
        "route_change_reason": sanitize_untrusted_text(reason, 300),
        "verification_required": True,
    }


async def get_vehicle_locations(
    db: AsyncSession,
    vehicle_id: Optional[str] = None,
    region: Optional[str] = None,
) -> List[Dict[str, Any]]:
    stmt = select(Vehicle)
    if vehicle_id:
        stmt = stmt.where(Vehicle.id == vehicle_id)
    vehicles = list((await db.execute(stmt.order_by(Vehicle.callsign.asc()))).scalars().all())
    return [
        {
            "vehicle_id": v.id,
            "callsign": v.callsign,
            "registration_number": v.registration_number,
            "vehicle_type": v.vehicle_type,
            "coordinates": {"latitude": v.current_lat, "longitude": v.current_lon},
            "current_status": v.current_status,
            "speed": v.current_speed_kmh,
            "capacity_kg": v.capacity_kg,
            "home_warehouse_id": v.home_warehouse_id,
            "driver_name": v.driver_name,
            "is_simulated": v.is_simulated,
            "last_updated": v.last_updated.isoformat(),
        }
        for v in vehicles
    ]


async def update_vehicle_status(
    db: AsyncSession,
    vehicle_id: str,
    status: str,
    location: Optional[Dict[str, float]] = None,
    incident_details: Optional[str] = None,
    actor_id: str = "system",
    actor_role: str = "field_responder",
) -> Dict[str, Any]:
    veh = (await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))).scalar_one_or_none()
    if not veh:
        raise EntityNotFoundError("Vehicle", vehicle_id)

    now = datetime.now(timezone.utc)
    veh.current_status = status
    if location:
        veh.current_lat = float(location.get("latitude", veh.current_lat))
        veh.current_lon = float(location.get("longitude", veh.current_lon))
        if "speed" in location:
            veh.current_speed_kmh = float(location["speed"])
    veh.last_updated = now

    loc_rec = VehicleLocation(
        vehicle_id=veh.id,
        latitude=veh.current_lat,
        longitude=veh.current_lon,
        geom=point_wkt(veh.current_lon, veh.current_lat),
        speed_kmh=veh.current_speed_kmh,
        status=status,
        is_simulated=veh.is_simulated,
        recorded_at=now,
    )
    db.add(loc_rec)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="vehicle.status_updated",
        resource_type="vehicle",
        resource_id=veh.id,
        details={"status": status, "incident_details": sanitize_untrusted_text(incident_details or "", 300)},
    )
    await event_hub.publish(
        "vehicle.location.updated",
        {
            "vehicle_id": veh.id,
            "callsign": veh.callsign,
            "coordinates": {"latitude": veh.current_lat, "longitude": veh.current_lon},
            "status": veh.current_status,
            "speed": veh.current_speed_kmh,
            "is_simulated": veh.is_simulated,
        },
    )
    return {
        "vehicle_id": veh.id,
        "callsign": veh.callsign,
        "current_status": veh.current_status,
        "coordinates": {"latitude": veh.current_lat, "longitude": veh.current_lon},
        "last_updated": now.isoformat(),
    }


async def assign_vehicle(
    db: AsyncSession,
    vehicle_id: str,
    delivery_id: str,
    actor_id: str = "system",
    actor_role: str = "emergency_manager",
) -> Dict[str, Any]:
    veh = (await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))).scalar_one_or_none()
    if not veh:
        raise EntityNotFoundError("Vehicle", vehicle_id)
    delivery = (await db.execute(select(Delivery).where(Delivery.id == delivery_id))).scalar_one_or_none()
    if not delivery:
        raise EntityNotFoundError("Delivery", delivery_id)

    delivery.vehicle_id = veh.id
    delivery.status = "in_transit"
    delivery.dispatched_at = delivery.dispatched_at or datetime.now(timezone.utc)
    veh.current_status = "dispatched"
    veh.current_speed_kmh = 34.0
    veh.last_updated = datetime.now(timezone.utc)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="vehicle.assigned",
        resource_type="delivery",
        resource_id=delivery.id,
        details={"vehicle_id": veh.id, "callsign": veh.callsign},
    )
    await event_hub.publish(
        "delivery.started",
        {
            "delivery_id": delivery.id,
            "tracking_code": delivery.tracking_code,
            "vehicle_id": veh.id,
            "callsign": veh.callsign,
        },
    )
    return {
        "assignment_id": f"asgn-{delivery.id}-{veh.id}",
        "vehicle_id": veh.id,
        "delivery_id": delivery.id,
        "assignment_status": "assigned_and_dispatched",
    }
