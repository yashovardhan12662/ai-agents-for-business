from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntityNotFoundError
from app.models.disasters import Disaster, ReliefCamp
from app.models.logistics import Vehicle
from app.models.supply_chain import Inventory, Product, ResourceRequest, Warehouse
from app.optimization.allocator import (
    CampDemandInput,
    ProductSpecInput,
    WarehouseSupplyInput,
    solve_resource_allocation,
)
from app.optimization.vrptw import DeliveryTaskInput, VehicleInput, solve_vrptw_assignment
from app.services.realtime import event_hub


async def optimize_resource_allocation(
    db: AsyncSession,
    disaster_id: str,
    affected_camps: Optional[List[str]] = None,
    available_warehouses: Optional[List[str]] = None,
    available_resources: Optional[List[str]] = None,
    priority_weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    disaster = (await db.execute(select(Disaster).where(Disaster.id == disaster_id))).scalar_one_or_none()
    if not disaster:
        raise EntityNotFoundError("Disaster", disaster_id)

    camp_stmt = select(ReliefCamp).where(ReliefCamp.disaster_id == disaster_id)
    if affected_camps:
        camp_stmt = camp_stmt.where(ReliefCamp.id.in_(affected_camps))
    camps = list((await db.execute(camp_stmt)).scalars().all())

    wh_stmt = select(Warehouse).where(Warehouse.operating_status == "operational")
    if available_warehouses:
        wh_stmt = wh_stmt.where(Warehouse.id.in_(available_warehouses))
    warehouses = list((await db.execute(wh_stmt)).scalars().all())

    prod_stmt = select(Product)
    if available_resources:
        prod_stmt = prod_stmt.where(Product.id.in_(available_resources) | Product.category.in_(available_resources))
    products = list((await db.execute(prod_stmt)).scalars().all())

    prod_specs: Dict[str, ProductSpecInput] = {}
    for p in products:
        crit = 1.6 if p.category in ("water", "medicine") else 1.2 if p.category == "food" else 1.0
        prod_specs[p.id] = ProductSpecInput(
            product_id=p.id,
            name=p.name,
            unit=p.unit,
            weight_kg=p.weight_kg,
            criticality_weight=crit,
        )

    # Build camp demand inputs from open resource requests (or occupancy baseline)
    req_rows = list(
        (await db.execute(select(ResourceRequest).where(ResourceRequest.disaster_id == disaster_id))).scalars().all()
    )
    reqs_by_camp_prod: Dict[str, Dict[str, int]] = defaultdict(dict)
    for rr in req_rows:
        rem = max(0, rr.requested_quantity - rr.fulfilled_quantity)
        if rem > 0:
            reqs_by_camp_prod[rr.camp_id][rr.product_id] = reqs_by_camp_prod[rr.camp_id].get(rr.product_id, 0) + rem

    camp_inputs: List[CampDemandInput] = []
    for c in camps:
        demands = dict(reqs_by_camp_prod.get(c.id, {}))
        if not demands:
            for p in products:
                demands[p.id] = max(10, int(round(c.current_occupancy * p.min_daily_per_person * 2)))
        camp_inputs.append(
            CampDemandInput(
                camp_id=c.id,
                camp_name=c.name,
                latitude=c.latitude,
                longitude=c.longitude,
                population=c.current_occupancy,
                priority_level=c.priority_level,
                deadline_hours=6.0 if c.priority_level <= 1 else 12.0,
                demands=demands,
            )
        )

    # Build warehouse supply inputs + fleet capacity per warehouse
    inv_rows = list((await db.execute(select(Inventory).where(Inventory.warehouse_id.is_not(None)))).scalars().all())
    stock_by_wh: Dict[str, Dict[str, int]] = defaultdict(dict)
    for inv in inv_rows:
        if inv.warehouse_id:
            stock_by_wh[inv.warehouse_id][inv.product_id] = stock_by_wh[inv.warehouse_id].get(inv.product_id, 0) + inv.available_quantity

    veh_rows = list((await db.execute(select(Vehicle).where(Vehicle.current_status.in_(["available", "assigned"])))).scalars().all())
    cap_by_wh: Dict[str, float] = defaultdict(float)
    for v in veh_rows:
        if v.home_warehouse_id:
            cap_by_wh[v.home_warehouse_id] += v.capacity_kg

    wh_inputs: List[WarehouseSupplyInput] = []
    for w in warehouses:
        wh_inputs.append(
            WarehouseSupplyInput(
                warehouse_id=w.id,
                warehouse_name=w.name,
                latitude=w.latitude,
                longitude=w.longitude,
                available_stock=stock_by_wh.get(w.id, {}),
                vehicle_capacity_kg=cap_by_wh.get(w.id, 15000.0) or 15000.0,
            )
        )

    result = solve_resource_allocation(
        camps=camp_inputs,
        warehouses=wh_inputs,
        products=prod_specs,
        priority_weights=priority_weights,
    )
    result["disaster_id"] = disaster_id
    metrics = result.pop("metrics", {})
    result["explanation"] = (
        f"OR-Tools solver reached {result['optimization_status']} allocating {metrics.get('total_allocated_units', 0)} "
        f"of {metrics.get('total_requested_units', 0)} requested units ({metrics.get('fill_rate_percent', 0)}% fill rate) "
        f"across {metrics.get('camps_covered', 0)} camps from {metrics.get('warehouses_utilized', 0)} warehouses."
    )

    await event_hub.publish(
        "allocation.completed",
        {
            "disaster_id": disaster_id,
            "optimization_status": result["optimization_status"],
            "fill_rate_percent": metrics.get("fill_rate_percent", 0),
            "allocations_count": len(result["allocation_plan"]),
        },
    )
    return result


async def optimize_vehicle_assignment(
    db: AsyncSession,
    delivery_requests: Optional[List[Dict[str, Any]]] = None,
    available_vehicles: Optional[List[str]] = None,
    warehouse_locations: Optional[Dict[str, Dict[str, float]]] = None,
    destination_locations: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Any]:
    veh_stmt = select(Vehicle).where(Vehicle.current_status.in_(["available", "idle"]))
    if available_vehicles:
        veh_stmt = select(Vehicle).where(Vehicle.id.in_(available_vehicles))
    vehicles = list((await db.execute(veh_stmt)).scalars().all())

    # If delivery_requests not explicitly supplied, derive from active camps & warehouses
    tasks: List[DeliveryTaskInput] = []
    if delivery_requests:
        for idx, dr in enumerate(delivery_requests):
            origin_id = dr.get("warehouse_id", "wh-0")
            dest_id = dr.get("camp_id", f"camp-{idx}")
            o_loc = (warehouse_locations or {}).get(origin_id) or {
                "latitude": float(dr.get("origin_lat", 17.4699)),
                "longitude": float(dr.get("origin_lon", 78.4422)),
            }
            d_loc = (destination_locations or {}).get(dest_id) or {
                "latitude": float(dr.get("dest_lat", 17.3457)),
                "longitude": float(dr.get("dest_lon", 78.5522)),
            }
            tasks.append(
                DeliveryTaskInput(
                    delivery_ref=str(dr.get("delivery_ref", f"TASK-{idx + 1}")),
                    origin_id=origin_id,
                    origin_lat=float(o_loc["latitude"]),
                    origin_lon=float(o_loc["longitude"]),
                    destination_id=dest_id,
                    dest_lat=float(d_loc["latitude"]),
                    dest_lon=float(d_loc["longitude"]),
                    demand_kg=float(dr.get("demand_kg", 800.0)),
                    time_window_min=(int(dr.get("tw_start_min", 0)), int(dr.get("tw_end_min", 240))),
                )
            )
    else:
        camps = list((await db.execute(select(ReliefCamp).order_by(ReliefCamp.priority_level.asc()))).scalars().all())
        warehouses = list((await db.execute(select(Warehouse))).scalars().all())
        default_wh = warehouses[0] if warehouses else None
        for c in camps:
            tasks.append(
                DeliveryTaskInput(
                    delivery_ref=f"CAMP-{c.id}",
                    origin_id=default_wh.id if default_wh else "wh-central",
                    origin_lat=default_wh.latitude if default_wh else 17.4699,
                    origin_lon=default_wh.longitude if default_wh else 78.4422,
                    destination_id=c.id,
                    dest_lat=c.latitude,
                    dest_lon=c.longitude,
                    demand_kg=max(450.0, round(c.current_occupancy * 2.2, 1)),
                    time_window_min=(0, 180 if c.priority_level <= 1 else 320),
                )
            )

    vehicle_inputs = [
        VehicleInput(
            vehicle_id=v.id,
            callsign=v.callsign,
            start_lat=v.current_lat,
            start_lon=v.current_lon,
            capacity_kg=v.capacity_kg,
            speed_kmh=v.current_speed_kmh or 32.0,
        )
        for v in vehicles
    ]
    return solve_vrptw_assignment(tasks=tasks, vehicles=vehicle_inputs)


async def simulate_relief_scenario(
    db: AsyncSession,
    disaster_id: str,
    scenario_parameters: Optional[Dict[str, Any]] = None,
    available_resources: Optional[Dict[str, int]] = None,
    vehicle_capacity: Optional[float] = None,
) -> Dict[str, Any]:
    params = scenario_parameters or {}
    demand_multiplier = float(params.get("demand_multiplier", 1.35))
    supply_multiplier = float(params.get("supply_multiplier", 0.85))
    scenario_name = str(params.get("scenario_name", f"Surge x{demand_multiplier} / Supply x{supply_multiplier}"))

    baseline = await optimize_resource_allocation(db, disaster_id=disaster_id)

    # Run stress scenario in-memory without mutating DB stock
    camps = list((await db.execute(select(ReliefCamp).where(ReliefCamp.disaster_id == disaster_id))).scalars().all())
    warehouses = list((await db.execute(select(Warehouse).where(Warehouse.operating_status == "operational"))).scalars().all())
    products = list((await db.execute(select(Product))).scalars().all())
    inv_rows = list((await db.execute(select(Inventory).where(Inventory.warehouse_id.is_not(None)))).scalars().all())
    req_rows = list((await db.execute(select(ResourceRequest).where(ResourceRequest.disaster_id == disaster_id))).scalars().all())

    prod_specs = {
        p.id: ProductSpecInput(p.id, p.name, p.unit, p.weight_kg, 1.5 if p.category in ("water", "medicine") else 1.0)
        for p in products
    }
    reqs_by_camp_prod: Dict[str, Dict[str, int]] = defaultdict(dict)
    for rr in req_rows:
        rem = max(0, rr.requested_quantity - rr.fulfilled_quantity)
        if rem > 0:
            reqs_by_camp_prod[rr.camp_id][rr.product_id] = int(round((reqs_by_camp_prod[rr.camp_id].get(rr.product_id, 0) + rem) * demand_multiplier))

    camp_inputs = [
        CampDemandInput(
            camp_id=c.id,
            camp_name=c.name,
            latitude=c.latitude,
            longitude=c.longitude,
            population=int(round(c.current_occupancy * demand_multiplier)),
            priority_level=c.priority_level,
            deadline_hours=6.0,
            demands=reqs_by_camp_prod.get(c.id, {p.id: max(10, int(c.current_occupancy * demand_multiplier)) for p in products}),
        )
        for c in camps
    ]

    stock_by_wh: Dict[str, Dict[str, int]] = defaultdict(dict)
    for inv in inv_rows:
        if inv.warehouse_id:
            base_qty = available_resources.get(inv.product_id, inv.available_quantity) if available_resources else inv.available_quantity
            stock_by_wh[inv.warehouse_id][inv.product_id] = stock_by_wh[inv.warehouse_id].get(inv.product_id, 0) + int(round(base_qty * supply_multiplier))

    wh_inputs = [
        WarehouseSupplyInput(
            warehouse_id=w.id,
            warehouse_name=w.name,
            latitude=w.latitude,
            longitude=w.longitude,
            available_stock=stock_by_wh.get(w.id, {}),
            vehicle_capacity_kg=vehicle_capacity or 12000.0,
        )
        for w in warehouses
    ]

    stressed = solve_resource_allocation(camps=camp_inputs, warehouses=wh_inputs, products=prod_specs)
    shortages = [
        {"camp_id": camp_id, "unmet_products": unmet}
        for camp_id, unmet in stressed.get("unmet_demand", {}).items()
    ]
    base_alloc = sum(i["quantity"] for i in baseline.get("allocation_plan", []))
    stress_alloc = sum(i["quantity"] for i in stressed.get("allocation_plan", []))

    return {
        "disaster_id": disaster_id,
        "scenario_name": scenario_name,
        "scenario_results": {
            "optimization_status": stressed["optimization_status"],
            "allocated_units": stress_alloc,
            "camps_served": len(stressed["quantities_per_camp"]),
            "demand_multiplier": demand_multiplier,
            "supply_multiplier": supply_multiplier,
        },
        "resource_shortages": shortages,
        "delivery_performance": {
            "baseline_fill_units": base_alloc,
            "scenario_fill_units": stress_alloc,
            "estimated_vehicle_pressure_percent": round(min(100.0, (stress_alloc / max(1.0, (vehicle_capacity or 12000.0))) * 100.0), 1),
        },
        "comparison_metrics": {
            "baseline_unmet_camps": len(baseline.get("unmet_demand", {})),
            "scenario_unmet_camps": len(shortages),
            "delta_allocated_units": stress_alloc - base_alloc,
        },
    }
