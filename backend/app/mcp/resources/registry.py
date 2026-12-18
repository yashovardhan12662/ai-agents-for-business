import json
from datetime import datetime, timezone

from mcp.server.mcpserver import MCPServer
from sqlalchemy import func, select

from app.core.security import mask_sensitive_contact
from app.database.session import session_scope
from app.mcp.auth.guard import get_current_caller
from app.models.disasters import Disaster, ReliefCamp
from app.models.logistics import Approval, Delivery, ReliefOrder, Vehicle
from app.models.supply_chain import Inventory, Product, Supplier, Warehouse
from app.services.disaster_service import get_disaster_status, get_weather_alerts_service


def register_mcp_resources(mcp: MCPServer) -> None:
    """Register the 7 read-only RESQGRID MCP resources with access-control redaction."""

    @mcp.resource(
        "resqgrid://disasters/active",
        name="Active Disasters",
        description="Structured list of active emergencies, affected regions, severity, and data freshness.",
        mime_type="application/json",
    )
    async def active_disasters_resource() -> str:
        async with session_scope() as db:
            items = await get_disaster_status(db)
            active = [d for d in items if d["status"] == "active"]
            return json.dumps({"disasters": active, "count": len(active)}, default=str)

    @mcp.resource(
        "resqgrid://weather/alerts",
        name="Active Weather Alerts",
        description="Current weather advisories and flood warnings around active disaster coordinates.",
        mime_type="application/json",
    )
    async def weather_alerts_resource() -> str:
        async with session_scope() as db:
            dis = (await db.execute(select(Disaster).where(Disaster.status == "active"))).scalars().first()
        lat = dis.latitude if dis else 17.3850
        lon = dis.longitude if dis else 78.4867
        alerts = await get_weather_alerts_service(lat, lon, 40.0)
        return json.dumps({"center": {"latitude": lat, "longitude": lon}, "alerts": alerts}, default=str)

    @mcp.resource(
        "resqgrid://suppliers/available",
        name="Available Suppliers",
        description="Regional suppliers with verification status and redacted contact metadata for lower-privilege roles.",
        mime_type="application/json",
    )
    async def available_suppliers_resource() -> str:
        caller = get_current_caller()
        can_view_contact = caller.caller_role in ("admin", "emergency_manager", "logistics_operator")
        async with session_scope() as db:
            suppliers = list((await db.execute(select(Supplier).where(Supplier.operating_status == "operational"))).scalars().all())
            payload = [
                {
                    "supplier_id": s.id,
                    "name": s.name,
                    "region": s.region,
                    "verification_status": s.verification_status,
                    "reliability_score": s.reliability_score,
                    "lead_time_hours": s.lead_time_hours,
                    "categories": s.categories,
                    "contact_email": s.contact_email if can_view_contact else mask_sensitive_contact(s.contact_email),
                    "is_simulated": s.is_simulated,
                }
                for s in suppliers
            ]
            return json.dumps({"suppliers": payload, "count": len(payload), "redacted": not can_view_contact}, default=str)

    @mcp.resource(
        "resqgrid://inventory/summary",
        name="Inventory Summary",
        description="Aggregated stock availability and reserved quantities across depots and products.",
        mime_type="application/json",
    )
    async def inventory_summary_resource() -> str:
        async with session_scope() as db:
            rows = (
                await db.execute(
                    select(
                        Product.id,
                        Product.name,
                        Product.category,
                        Product.unit,
                        func.coalesce(func.sum(Inventory.available_quantity), 0),
                        func.coalesce(func.sum(Inventory.reserved_quantity), 0),
                    )
                    .join(Inventory, Inventory.product_id == Product.id)
                    .group_by(Product.id, Product.name, Product.category, Product.unit)
                )
            ).all()
            summary = [
                {
                    "product_id": r[0],
                    "name": r[1],
                    "category": r[2],
                    "unit": r[3],
                    "available_quantity": int(r[4]),
                    "reserved_quantity": int(r[5]),
                }
                for r in rows
            ]
            return json.dumps({"inventory_summary": summary}, default=str)

    @mcp.resource(
        "resqgrid://fleet/locations",
        name="Fleet Locations",
        description="Live or simulated GPS coordinates and status of relief fleet vehicles.",
        mime_type="application/json",
    )
    async def fleet_locations_resource() -> str:
        async with session_scope() as db:
            vehicles = list((await db.execute(select(Vehicle))).scalars().all())
            data = [
                {
                    "vehicle_id": v.id,
                    "callsign": v.callsign,
                    "vehicle_type": v.vehicle_type,
                    "status": v.current_status,
                    "coordinates": {"latitude": v.current_lat, "longitude": v.current_lon},
                    "speed_kmh": v.current_speed_kmh,
                    "is_simulated": v.is_simulated,
                    "last_updated": v.last_updated.isoformat(),
                }
                for v in vehicles
            ]
            return json.dumps({"vehicles": data, "count": len(data)}, default=str)

    @mcp.resource(
        "resqgrid://deliveries/active",
        name="Active Deliveries",
        description="Current scheduled, in-transit, and delayed emergency deliveries.",
        mime_type="application/json",
    )
    async def active_deliveries_resource() -> str:
        async with session_scope() as db:
            deliveries = list(
                (await db.execute(select(Delivery).where(Delivery.status.in_(["scheduled", "in_transit", "delayed"])))).scalars().all()
            )
            data = [
                {
                    "delivery_id": d.id,
                    "tracking_code": d.tracking_code,
                    "order_id": d.order_id,
                    "vehicle_id": d.vehicle_id,
                    "status": d.status,
                    "delay_minutes": d.delay_minutes,
                    "eta": d.eta.isoformat() if d.eta else None,
                    "is_simulated": d.is_simulated,
                }
                for d in deliveries
            ]
            return json.dumps({"deliveries": data, "count": len(data)}, default=str)

    @mcp.resource(
        "resqgrid://operations/summary",
        name="Operations Summary",
        description="Executive operational snapshot across disasters, camps, warehouses, orders, and pending approvals.",
        mime_type="application/json",
    )
    async def operations_summary_resource() -> str:
        async with session_scope() as db:
            active_disasters = (await db.execute(select(func.count(Disaster.id)).where(Disaster.status == "active"))).scalar_one()
            camps = (await db.execute(select(func.count(ReliefCamp.id)))).scalar_one()
            warehouses = (await db.execute(select(func.count(Warehouse.id)))).scalar_one()
            pending_approvals = (await db.execute(select(func.count(Approval.id)).where(Approval.status == "pending"))).scalar_one()
            open_orders = (await db.execute(select(func.count(ReliefOrder.id)).where(ReliefOrder.status != "completed"))).scalar_one()
            delayed_deliveries = (await db.execute(select(func.count(Delivery.id)).where(Delivery.status == "delayed"))).scalar_one()
            return json.dumps(
                {
                    "active_disasters": int(active_disasters),
                    "active_camps": int(camps),
                    "warehouses": int(warehouses),
                    "pending_approvals": int(pending_approvals),
                    "open_orders": int(open_orders),
                    "delayed_deliveries": int(delayed_deliveries),
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "simulation_notice": "Demo entities with is_simulated=true represent simulated scenarios.",
                },
                default=str,
            )
