from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntityNotFoundError
from app.models.disasters import AffectedArea, ReliefCamp
from app.models.supply_chain import DemandForecast, Inventory, Product, ResourceRequest
from app.services.realtime import event_hub

SPHERE_BASELINE_PER_PERSON_DAY = {
    "water": 3.0,      # liters/person/day emergency drinking minimum (Sphere minimum 2.5-3L)
    "food": 1.0,       # meal kits / rations per person/day
    "medicine": 0.25,  # emergency medical/ORS kit units per person/day
    "hygiene": 0.35,   # sanitation/hygiene kit share per person/day
    "equipment": 0.15, # tarpaulins/solar lamps/blankets factor
}


async def calculate_resource_demand(
    db: AsyncSession,
    camp_id: str,
    affected_population: Optional[int] = None,
    emergency_duration_days: int = 3,
    resource_categories: Optional[List[str]] = None,
) -> Dict[str, Any]:
    camp = (await db.execute(select(ReliefCamp).where(ReliefCamp.id == camp_id))).scalar_one_or_none()
    if not camp:
        raise EntityNotFoundError("ReliefCamp", camp_id)

    pop = affected_population if affected_population is not None else camp.current_occupancy
    days = max(1, min(30, emergency_duration_days))
    cats = [c.lower() for c in resource_categories] if resource_categories else ["water", "food", "medicine", "equipment", "hygiene"]

    products = list((await db.execute(select(Product))).scalars().all())
    filtered_products = [p for p in products if p.category.lower() in cats]

    # Pending explicit resource requests for camp
    req_rows = list((await db.execute(select(ResourceRequest).where(ResourceRequest.camp_id == camp_id))).scalars().all())
    req_by_prod: Dict[str, int] = {}
    for rr in req_rows:
        remaining = max(0, rr.requested_quantity - rr.fulfilled_quantity)
        req_by_prod[rr.product_id] = req_by_prod.get(rr.product_id, 0) + remaining

    items: List[Dict[str, Any]] = []
    shortages_detected: List[Dict[str, Any]] = []

    for prod in filtered_products:
        per_person_day = prod.min_daily_per_person or SPHERE_BASELINE_PER_PERSON_DAY.get(prod.category.lower(), 0.2)
        baseline_qty = int(round(pop * days * per_person_day))
        explicit_qty = req_by_prod.get(prod.id, 0)
        required_qty = max(baseline_qty, explicit_qty)

        avail_sum = (
            await db.execute(select(func.coalesce(func.sum(Inventory.available_quantity), 0)).where(Inventory.product_id == prod.id))
        ).scalar_one()
        avail_int = int(avail_sum or 0)
        shortage_qty = max(0, required_qty - avail_int)

        priority = (
            "critical"
            if prod.category in ("water", "medicine") or camp.priority_level <= 1
            else "high"
            if prod.category == "food"
            else "medium"
        )
        item = {
            "resource_name": prod.name,
            "product_id": prod.id,
            "category": prod.category,
            "required_quantity": required_qty,
            "available_in_region": avail_int,
            "shortage_quantity": shortage_qty,
            "unit": prod.unit,
            "priority": priority,
            "calculation_method": f"Sphere baseline ({per_person_day}/person/day * {pop} pop * {days}d) vs open camp requests ({explicit_qty})",
        }
        items.append(item)
        if shortage_qty > 0 or explicit_qty > 0:
            shortages_detected.append(item)

    now = datetime.now(timezone.utc)
    assumptions = [
        f"Uses Sphere humanitarian baseline consumption rates multiplied by {pop} occupants for {days} days.",
        "Assumes 100% of camp occupants rely on relief distribution without household reserve buffers.",
        "Regional available inventory aggregates across operational warehouses and suppliers prior to route feasibility check.",
    ]
    limitations = [
        "Does not capture sudden spontaneous camp influxes or hospital surge referrals beyond current occupancy.",
        "Perishable shelf-life and cold-chain loss rates are approximated unless field audits are updated.",
    ]

    forecast_record = DemandForecast(
        disaster_id=camp.disaster_id,
        area_id=camp.affected_area_id,
        camp_id=camp.id,
        horizon_days=days,
        population_estimate=pop,
        forecast_payload={"items": items},
        shortages_payload=shortages_detected,
        confidence_score=0.79,
        assumptions=assumptions,
        limitations=limitations,
    )
    db.add(forecast_record)
    await db.flush()

    await event_hub.publish(
        "demand.created",
        {"camp_id": camp.id, "camp_name": camp.name, "items_count": len(items), "population": pop},
    )
    if shortages_detected:
        await event_hub.publish(
            "shortage.detected",
            {"camp_id": camp.id, "camp_name": camp.name, "shortage_items": len(shortages_detected)},
        )

    return {
        "camp_id": camp.id,
        "camp_name": camp.name,
        "affected_population": pop,
        "emergency_duration_days": days,
        "items": items,
        "assumptions": assumptions,
        "limitations": limitations,
        "data_freshness": now.isoformat(),
    }


async def forecast_future_demand(
    db: AsyncSession,
    area_id: str,
    forecast_days: int = 5,
    population_estimate: Optional[int] = None,
    historical_consumption: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    area = (await db.execute(select(AffectedArea).where(AffectedArea.id == area_id))).scalar_one_or_none()
    if not area:
        raise EntityNotFoundError("AffectedArea", area_id)

    pop = population_estimate if population_estimate is not None else max(500, int(area.population * 0.25))
    days = max(1, min(30, forecast_days))
    hist = historical_consumption or {}
    products = list((await db.execute(select(Product))).scalars().all())

    # Surge multiplier for flood displacement escalation over days 1-3
    surge_factor = 1.15 if area.risk_level in ("critical", "high") else 1.05
    forecasted_demand: Dict[str, Any] = {}
    resource_shortages: List[Dict[str, Any]] = []

    for prod in products:
        base_rate = float(hist.get(prod.category, prod.min_daily_per_person))
        projected_qty = int(round(pop * days * base_rate * surge_factor))
        avail_sum = (
            await db.execute(select(func.coalesce(func.sum(Inventory.available_quantity), 0)).where(Inventory.product_id == prod.id))
        ).scalar_one()
        avail_int = int(avail_sum or 0)
        deficit = max(0, projected_qty - avail_int)
        forecasted_demand[prod.name] = {
            "product_id": prod.id,
            "category": prod.category,
            "projected_quantity": projected_qty,
            "unit": prod.unit,
            "daily_rate": round(pop * base_rate * surge_factor, 1),
        }
        if deficit > 0:
            resource_shortages.append(
                {
                    "product_id": prod.id,
                    "resource_name": prod.name,
                    "projected_demand": projected_qty,
                    "available_stock": avail_int,
                    "shortage_quantity": deficit,
                    "unit": prod.unit,
                }
            )

    assumptions = [
        f"Applies a {surge_factor:.2f}x flood-displacement surge multiplier for area risk level '{area.risk_level}'.",
        f"Estimated shelter-dependent population is {pop} out of total area population {area.population}.",
    ]
    limitations = [
        "Historical consumption telemetry is sparse during rapid-onset flooding; baseline defaults substitute missing SKUs.",
        "Forecast accuracy degrades beyond 72 hours without updated camp registration headcounts.",
    ]
    now = datetime.now(timezone.utc)
    confidence = 0.74 if hist else 0.66

    record = DemandForecast(
        disaster_id=area.disaster_id,
        area_id=area.id,
        horizon_days=days,
        population_estimate=pop,
        forecast_payload=forecasted_demand,
        shortages_payload=resource_shortages,
        confidence_score=confidence,
        assumptions=assumptions,
        limitations=limitations,
    )
    db.add(record)
    await db.flush()

    return {
        "area_id": area.id,
        "area_name": area.name,
        "forecast_days": days,
        "population_estimate": pop,
        "forecasted_demand": forecasted_demand,
        "resource_shortages": resource_shortages,
        "confidence_score": confidence,
        "assumptions": assumptions,
        "limitations": limitations,
        "data_freshness": now.isoformat(),
    }
