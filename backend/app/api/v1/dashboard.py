from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.llm import llm_router
from app.api.deps import CurrentUser, get_current_user, require_permission
from app.core.config import get_settings
from app.database.session import get_db
from app.models.disasters import AffectedArea, Disaster, ReliefCamp
from app.models.logistics import Approval, Delivery, DeliveryIncident, ReliefOrder, Route, Vehicle
from app.models.supply_chain import Inventory, Product, ResourceRequest, Supplier, Warehouse
from app.models.telemetry_audit import AgentExecution, AuditLog, Notification
from app.schemas.agents import DashboardSummaryOut
from app.services.external_adapters import osm_adapter
from app.services.realtime import event_hub

router = APIRouter(prefix="/dashboard", tags=["Command Centre & Telemetry"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def get_dashboard_summary(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    active_disasters = (await db.execute(select(func.count(Disaster.id)).where(Disaster.status == "active"))).scalar_one()
    critical_alerts = (
        await db.execute(select(func.count(Disaster.id)).where(Disaster.status == "active", Disaster.severity.in_(["critical", "high"])))
    ).scalar_one()
    total_pop = (await db.execute(select(func.coalesce(func.sum(Disaster.affected_population), 0)).where(Disaster.status == "active"))).scalar_one()
    active_camps = (await db.execute(select(func.count(ReliefCamp.id)).where(ReliefCamp.status == "active"))).scalar_one()
    avail_units = (await db.execute(select(func.coalesce(func.sum(Inventory.available_quantity), 0)))).scalar_one()

    # Critical shortages: open requests with priority=critical or remaining > regional warehouse stock
    reqs = list((await db.execute(select(ResourceRequest).where(ResourceRequest.status != "fulfilled"))).scalars().all())
    critical_shortages = sum(1 for r in reqs if r.priority == "critical" and (r.requested_quantity - r.fulfilled_quantity) > 0)

    avail_suppliers = (await db.execute(select(func.count(Supplier.id)).where(Supplier.operating_status == "operational"))).scalar_one()
    active_vehicles = (
        await db.execute(select(func.count(Vehicle.id)).where(Vehicle.current_status.in_(["in_transit", "dispatched", "available", "delayed"])))
    ).scalar_one()
    completed_deliveries = (await db.execute(select(func.count(Delivery.id)).where(Delivery.status == "delivered"))).scalar_one()
    delayed_deliveries = (await db.execute(select(func.count(Delivery.id)).where(Delivery.status == "delayed"))).scalar_one()
    pending_approvals = (await db.execute(select(func.count(Approval.id)).where(Approval.status == "pending"))).scalar_one()

    return DashboardSummaryOut(
        active_disasters=int(active_disasters or 0),
        critical_alerts=int(critical_alerts or 0),
        total_affected_population=int(total_pop or 0),
        active_relief_camps=int(active_camps or 0),
        available_resources_units=int(avail_units or 0),
        critical_supply_shortages=int(critical_shortages),
        available_suppliers=int(avail_suppliers or 0),
        active_delivery_vehicles=int(active_vehicles or 0),
        completed_deliveries=int(completed_deliveries or 0),
        delayed_deliveries=int(delayed_deliveries or 0),
        active_ai_agents=7,
        pending_approvals=int(pending_approvals or 0),
        simulation_mode=True,
        generated_at=datetime.now(timezone.utc),
    )


@router.get("/map")
async def get_live_map_layers(
    disaster_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    dis_stmt = select(Disaster)
    if disaster_id:
        dis_stmt = dis_stmt.where(Disaster.id == disaster_id)
    disasters = list((await db.execute(dis_stmt)).scalars().all())
    areas = list((await db.execute(select(AffectedArea))).scalars().all())
    camps = list((await db.execute(select(ReliefCamp))).scalars().all())
    warehouses = list((await db.execute(select(Warehouse))).scalars().all())
    suppliers = list((await db.execute(select(Supplier))).scalars().all())
    vehicles = list((await db.execute(select(Vehicle))).scalars().all())
    routes = list((await db.execute(select(Route))).scalars().all())
    incidents = list((await db.execute(select(DeliveryIncident))).scalars().all())

    hospitals_wrapped = await osm_adapter.get_local_hospitals_and_roads(17.3850, 78.4867)

    road_closures = []
    for a in areas:
        for rc in (a.road_closures or []):
            road_closures.append({"area_id": a.id, "area_name": a.name, **rc})

    return {
        "disasters": [
            {
                "id": d.id,
                "title": d.title,
                "type": d.disaster_type,
                "severity": d.severity,
                "status": d.status,
                "risk_score": d.risk_score,
                "affected_population": d.affected_population,
                "latitude": d.latitude,
                "longitude": d.longitude,
                "is_simulated": d.is_simulated,
            }
            for d in disasters
        ],
        "affected_areas": [
            {
                "id": a.id,
                "disaster_id": a.disaster_id,
                "name": a.name,
                "risk_level": a.risk_level,
                "population": a.population,
                "water_level_m": a.water_level_m,
                "latitude": a.centroid_lat,
                "longitude": a.centroid_lon,
                "geojson": a.boundary_geojson,
                "is_simulated": a.is_simulated,
            }
            for a in areas
        ],
        "relief_camps": [
            {
                "id": c.id,
                "name": c.name,
                "disaster_id": c.disaster_id,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "capacity": c.capacity,
                "current_occupancy": c.current_occupancy,
                "priority_level": c.priority_level,
                "camp_type": c.camp_type,
                "is_simulated": c.is_simulated,
            }
            for c in camps
        ],
        "hospitals": hospitals_wrapped.get("payload", []),
        "warehouses": [
            {
                "id": w.id,
                "code": w.code,
                "name": w.name,
                "latitude": w.latitude,
                "longitude": w.longitude,
                "operating_status": w.operating_status,
                "is_simulated": w.is_simulated,
            }
            for w in warehouses
        ],
        "suppliers": [
            {
                "id": s.id,
                "name": s.name,
                "region": s.region,
                "latitude": s.latitude,
                "longitude": s.longitude,
                "verification_status": s.verification_status,
                "reliability_score": s.reliability_score,
                "is_simulated": s.is_simulated,
            }
            for s in suppliers
        ],
        "vehicles": [
            {
                "id": v.id,
                "callsign": v.callsign,
                "vehicle_type": v.vehicle_type,
                "status": v.current_status,
                "latitude": v.current_lat,
                "longitude": v.current_lon,
                "speed": v.current_speed_kmh,
                "is_simulated": v.is_simulated,
            }
            for v in vehicles
        ],
        "routes": [
            {
                "id": r.id,
                "origin_label": r.origin_label,
                "destination_label": r.destination_label,
                "distance_km": r.distance_km,
                "estimated_duration_min": r.estimated_duration_min,
                "status": r.status,
                "is_alternative": r.is_alternative,
                "route_confidence": r.route_confidence,
                "geojson": r.route_geojson,
                "is_simulated": r.is_simulated,
            }
            for r in routes
        ],
        "road_closures": road_closures,
        "incidents": [
            {
                "id": i.id,
                "delivery_id": i.delivery_id,
                "incident_type": i.incident_type,
                "latitude": i.latitude,
                "longitude": i.longitude,
                "description": i.description,
                "resolved": i.resolved,
            }
            for i in incidents
        ],
    }


@router.get("/analytics")
async def get_analytics(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    products = {p.id: p for p in (await db.execute(select(Product))).scalars().all()}
    inv_rows = list((await db.execute(select(Inventory))).scalars().all())
    req_rows = list((await db.execute(select(ResourceRequest))).scalars().all())
    orders = list((await db.execute(select(ReliefOrder))).scalars().all())
    deliveries = list((await db.execute(select(Delivery))).scalars().all())
    execs = list((await db.execute(select(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(50))).scalars().all())

    supply_vs_demand = []
    for pid, p in products.items():
        avail = sum(i.available_quantity for i in inv_rows if i.product_id == pid)
        reserved = sum(i.reserved_quantity for i in inv_rows if i.product_id == pid)
        demanded = sum(r.requested_quantity for r in req_rows if r.product_id == pid)
        supply_vs_demand.append(
            {
                "product": p.name.split("(")[0].strip()[:22],
                "category": p.category,
                "available": avail,
                "reserved": reserved,
                "demanded": demanded,
            }
        )

    delivery_breakdown = {}
    for d in deliveries:
        delivery_breakdown[d.status] = delivery_breakdown.get(d.status, 0) + 1

    order_breakdown = {}
    for o in orders:
        order_breakdown[o.status] = order_breakdown.get(o.status, 0) + 1

    agent_latency = {}
    for e in execs:
        bucket = agent_latency.setdefault(e.agent_name, {"runs": 0, "total_ms": 0})
        bucket["runs"] += 1
        bucket["total_ms"] += e.duration_ms
    agent_metrics = [
        {"agent": k.replace(" Agent", ""), "runs": v["runs"], "avg_ms": round(v["total_ms"] / max(1, v["runs"]), 1)}
        for k, v in agent_latency.items()
    ]

    return {
        "supply_vs_demand": supply_vs_demand,
        "delivery_breakdown": [{"status": k, "count": v} for k, v in delivery_breakdown.items()],
        "order_breakdown": [{"status": k, "count": v} for k, v in order_breakdown.items()],
        "agent_metrics": agent_metrics,
        "recent_events": event_hub.recent_events(20),
    }


@router.get("/settings")
async def get_system_settings(_user: CurrentUser = Depends(get_current_user)):
    settings = get_settings()
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database_backend": "PostgreSQL + PostGIS" if settings.is_postgres else "SQLite (Local Development)",
        "redis_enabled": settings.USE_REDIS,
        "llm_provider": llm_router.active_provider_name,
        "gemini_configured": bool(settings.GEMINI_API_KEY),
        "external_adapters": {
            "weather": "Open-Meteo Live API" if settings.USE_EXTERNAL_WEATHER_API else "Simulated Hyderabad Monsoon Fallback",
            "routing": "OSRM Live Routing" if settings.USE_EXTERNAL_ROUTING_API else "Spatial Corridor Simulator (OSRM Adapter)",
            "osm": "Overpass Live API" if settings.USE_EXTERNAL_OSM_API else "Simulated Hyderabad Facilities Fallback",
            "notifications": settings.NOTIFICATION_PROVIDER,
        },
        "guardrails": {
            "auto_approve_max_cost_inr": settings.AUTO_APPROVE_MAX_COST_INR,
            "approval_reservation_threshold_units": settings.APPROVAL_RESERVATION_THRESHOLD_UNITS,
            "rate_limit_requests_per_minute": settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
        },
    }


@router.get("/audit-logs")
async def get_audit_logs(
    limit: int = 80,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("audit:read")),
):
    rows = list((await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": a.id,
            "actor_id": a.actor_id,
            "actor_role": a.actor_role,
            "actor_type": a.actor_type,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/notifications")
async def get_notifications(
    limit: int = 40,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(Notification).order_by(Notification.created_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": n.id,
            "channel": n.channel,
            "recipient": n.recipient,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "delivery_status": n.delivery_status,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]
