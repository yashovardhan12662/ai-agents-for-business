from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.types import point_wkt
from app.models.disasters import ReliefCamp
from app.models.logistics import Delivery, ReliefOrder, Vehicle, VehicleLocation
from app.services.hyderabad_seed_data import seed_hyderabad_demo, step_simulated_gps
from app.services.realtime import event_hub


async def initialize_demo_data(db: AsyncSession) -> Dict[str, Any]:
    return await seed_hyderabad_demo(db)


async def advance_gps_simulation_tick(db: AsyncSession) -> Dict[str, Any]:
    """Advance all in-transit simulated vehicles one GPS step and broadcast live updates."""
    deliveries = list(
        (await db.execute(select(Delivery).where(Delivery.status.in_(["in_transit", "dispatched"])))).scalars().all()
    )
    updated_count = 0
    now = datetime.now(timezone.utc)

    for d in deliveries:
        if not d.vehicle_id:
            continue
        veh = (await db.execute(select(Vehicle).where(Vehicle.id == d.vehicle_id))).scalar_one_or_none()
        order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == d.order_id))).scalar_one_or_none()
        if not veh or not order:
            continue
        camp = (await db.execute(select(ReliefCamp).where(ReliefCamp.id == order.destination_camp_id))).scalar_one_or_none()
        if not camp:
            continue

        n_lat, n_lon, speed = step_simulated_gps(veh.current_lat, veh.current_lon, camp.latitude, camp.longitude)
        veh.current_lat = n_lat
        veh.current_lon = n_lon
        veh.current_speed_kmh = speed
        veh.last_updated = now
        db.add(
            VehicleLocation(
                vehicle_id=veh.id,
                latitude=n_lat,
                longitude=n_lon,
                geom=point_wkt(n_lon, n_lat),
                speed_kmh=speed,
                status=veh.current_status,
                is_simulated=True,
                recorded_at=now,
            )
        )
        await event_hub.publish(
            "vehicle.location.updated",
            {
                "vehicle_id": veh.id,
                "callsign": veh.callsign,
                "coordinates": {"latitude": n_lat, "longitude": n_lon},
                "speed": speed,
                "status": veh.current_status,
                "is_simulated": True,
            },
        )
        updated_count += 1

    await db.flush()
    return {"updated_vehicles": updated_count, "timestamp": now.isoformat(), "is_simulated": True}
