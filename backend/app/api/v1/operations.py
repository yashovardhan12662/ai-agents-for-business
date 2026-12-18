from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.mcp_client import AgentMCPGateway
from app.api.deps import CurrentUser, get_current_user, require_permission
from app.database.session import get_db
from app.mcp.auth.guard import MCPCallerContext, bind_caller_context
from app.mcp.server import mcp_server
from app.models.disasters import ReliefCamp
from app.models.logistics import Approval, Delivery, DeliveryIncident, OrderItem, ReliefOrder, Route
from app.models.supply_chain import DemandForecast, Product, ResourceRequest, Supplier, Warehouse
from app.models.telemetry_audit import AgentExecution, AgentMessage, MCPToolLog
from app.schemas.agents import MCPToolInvokeIn, WorkflowTriggerIn
from app.schemas.disaster import RegisterDisasterIn
from app.schemas.logistics import ApprovalDecisionIn
from app.services.demand_service import calculate_resource_demand, forecast_future_demand
from app.services.disaster_service import (
    assess_disaster_risk,
    get_affected_areas,
    get_disaster_status,
    get_weather_alerts_service,
    get_weather_forecast_service,
    list_relief_camps,
    register_disaster,
)
from app.services.optimization_service import (
    optimize_resource_allocation,
    optimize_vehicle_assignment,
    simulate_relief_scenario,
)
from app.services.order_delivery_service import (
    confirm_delivery,
    create_relief_order,
    execute_approved_order,
    report_delivery_incident,
    request_order_approval,
    review_approval,
    track_delivery,
)
from app.services.routing_fleet_service import (
    assign_vehicle,
    find_safe_routes,
    get_vehicle_locations,
    recalculate_route,
    update_vehicle_status,
)
from app.services.simulation_service import advance_gps_simulation_tick, initialize_demo_data
from app.services.supplier_inventory_service import (
    check_inventory,
    compare_suppliers,
    find_suppliers,
    get_supplier_details,
    reserve_inventory,
    update_inventory,
)
from app.workflows.emergency_workflow import resume_emergency_workflow, start_emergency_workflow

router = APIRouter(tags=["Emergency Operations, Optimization, Agents & MCP"])


# --- Disasters & Weather ---
@router.get("/disasters")
async def api_list_disasters(
    disaster_id: Optional[str] = None,
    disaster_type: Optional[str] = None,
    region: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_disaster_status(db, disaster_id=disaster_id, disaster_type=disaster_type, region=region)


@router.post("/disasters")
async def api_register_disaster(
    payload: RegisterDisasterIn,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("disaster:write")),
):
    res = await register_disaster(
        db,
        disaster_type=payload.disaster_type,
        location=payload.location,
        severity=payload.severity,
        description=payload.description,
        source=payload.source,
        affected_population=payload.affected_population,
        is_simulated=payload.is_simulated,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


@router.get("/disasters/{disaster_id}/areas")
async def api_affected_areas(
    disaster_id: str,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_affected_areas(db, disaster_id=disaster_id)


@router.get("/areas")
async def api_all_areas(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_affected_areas(db, disaster_id=None)


@router.post("/disasters/{disaster_id}/assess")
async def api_assess_risk(
    disaster_id: str,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("disaster:read")),
):
    res = await assess_disaster_risk(db, disaster_id=disaster_id)
    await db.commit()
    return res


@router.get("/weather/alerts")
async def api_weather_alerts(
    latitude: float = 17.3850,
    longitude: float = 78.4867,
    radius_km: float = 35.0,
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_weather_alerts_service(latitude=latitude, longitude=longitude, radius_km=radius_km)


@router.get("/weather/forecast")
async def api_weather_forecast(
    latitude: float = 17.3850,
    longitude: float = 78.4867,
    forecast_hours: int = 24,
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_weather_forecast_service(latitude=latitude, longitude=longitude, forecast_hours=forecast_hours)


# --- Relief Camps & Demand Forecasting ---
@router.get("/camps")
async def api_camps(
    disaster_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await list_relief_camps(db, disaster_id=disaster_id)


@router.get("/resource-requests")
async def api_resource_requests(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = (
        await db.execute(
            select(ResourceRequest, ReliefCamp, Product)
            .join(ReliefCamp, ResourceRequest.camp_id == ReliefCamp.id)
            .join(Product, ResourceRequest.product_id == Product.id)
        )
    ).all()
    return [
        {
            "id": rr.id,
            "disaster_id": rr.disaster_id,
            "camp_id": camp.id,
            "camp_name": camp.name,
            "product_id": prod.id,
            "product_name": prod.name,
            "category": prod.category,
            "unit": prod.unit,
            "requested_quantity": rr.requested_quantity,
            "fulfilled_quantity": rr.fulfilled_quantity,
            "priority": rr.priority,
            "status": rr.status,
            "is_simulated": rr.is_simulated,
        }
        for rr, camp, prod in rows
    ]


class DemandCalcReq(BaseModel):
    camp_id: str
    affected_population: Optional[int] = None
    emergency_duration_days: int = 3
    resource_categories: Optional[List[str]] = None


@router.post("/demand/calculate")
async def api_calc_demand(
    payload: DemandCalcReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("demand:write")),
):
    res = await calculate_resource_demand(
        db,
        camp_id=payload.camp_id,
        affected_population=payload.affected_population,
        emergency_duration_days=payload.emergency_duration_days,
        resource_categories=payload.resource_categories,
    )
    await db.commit()
    return res


class ForecastReq(BaseModel):
    area_id: str
    forecast_days: int = 5
    population_estimate: Optional[int] = None
    historical_consumption: Optional[Dict[str, float]] = None


@router.post("/demand/forecast")
async def api_forecast_demand(
    payload: ForecastReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("demand:read")),
):
    res = await forecast_future_demand(
        db,
        area_id=payload.area_id,
        forecast_days=payload.forecast_days,
        population_estimate=payload.population_estimate,
        historical_consumption=payload.historical_consumption,
    )
    await db.commit()
    return res


@router.get("/forecasts")
async def api_list_forecasts(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(DemandForecast).order_by(DemandForecast.created_at.desc()).limit(25))).scalars().all())
    return [
        {
            "id": f.id,
            "disaster_id": f.disaster_id,
            "area_id": f.area_id,
            "camp_id": f.camp_id,
            "horizon_days": f.horizon_days,
            "population_estimate": f.population_estimate,
            "confidence_score": f.confidence_score,
            "shortages_count": len(f.shortages_payload or []),
            "assumptions": f.assumptions,
            "limitations": f.limitations,
            "created_at": f.created_at.isoformat(),
        }
        for f in rows
    ]


# --- Suppliers, Warehouses & Inventory ---
@router.get("/suppliers")
async def api_list_suppliers(
    resource_type: Optional[str] = None,
    required_quantity: int = 500,
    max_distance_km: float = 120.0,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    if resource_type:
        return await find_suppliers(
            db,
            resource_type=resource_type,
            required_quantity=required_quantity,
            location={"latitude": 17.3850, "longitude": 78.4867},
            maximum_distance_km=max_distance_km,
        )
    sups = list((await db.execute(select(Supplier))).scalars().all())
    return [
        {
            "supplier_id": s.id,
            "supplier_name": s.name,
            "region": s.region,
            "address": s.address,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "reliability_score": s.reliability_score,
            "lead_time_hours": s.lead_time_hours,
            "verification_status": s.verification_status,
            "operating_status": s.operating_status,
            "categories": s.categories,
            "is_simulated": s.is_simulated,
        }
        for s in sups
    ]


class CompareSupReq(BaseModel):
    supplier_ids: List[str]
    resource_type: str
    required_quantity: int


@router.post("/suppliers/compare")
async def api_compare_suppliers(
    payload: CompareSupReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("supplier:read")),
):
    return await compare_suppliers(db, payload.supplier_ids, payload.resource_type, payload.required_quantity)


@router.get("/suppliers/{supplier_id}")
async def api_supplier_detail(
    supplier_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    can_view = user.role in ("admin", "emergency_manager", "logistics_operator")
    return await get_supplier_details(db, supplier_id=supplier_id, include_sensitive_contact=can_view)


@router.get("/warehouses")
async def api_warehouses(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    whs = list((await db.execute(select(Warehouse))).scalars().all())
    return [
        {
            "warehouse_id": w.id,
            "code": w.code,
            "name": w.name,
            "region": w.region,
            "address": w.address,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "capacity_units": w.capacity_units,
            "operating_status": w.operating_status,
            "is_simulated": w.is_simulated,
        }
        for w in whs
    ]


@router.get("/inventory")
async def api_inventory(
    supplier_id: Optional[str] = None,
    warehouse_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await check_inventory(db, supplier_id=supplier_id, warehouse_id=warehouse_id, resource_type=resource_type)


class ReserveInvReq(BaseModel):
    supplier_id: Optional[str] = None
    warehouse_id: Optional[str] = None
    resource_id: str
    quantity: int
    relief_order_id: str


@router.post("/inventory/reserve")
async def api_reserve_inventory(
    payload: ReserveInvReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("inventory:reserve")),
):
    res = await reserve_inventory(
        db,
        supplier_id=payload.supplier_id,
        warehouse_id=payload.warehouse_id,
        resource_id=payload.resource_id,
        quantity=payload.quantity,
        relief_order_id=payload.relief_order_id,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


class UpdateInvReq(BaseModel):
    warehouse_id: str
    resource_id: str
    quantity_change: int
    transaction_type: str
    reference_id: str


@router.post("/inventory/update")
async def api_update_inventory(
    payload: UpdateInvReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("inventory:write")),
):
    res = await update_inventory(
        db,
        warehouse_id=payload.warehouse_id,
        resource_id=payload.resource_id,
        quantity_change=payload.quantity_change,
        transaction_type=payload.transaction_type,
        reference_id=payload.reference_id,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


# --- Optimization & Routing ---
class OptAllocReq(BaseModel):
    disaster_id: str = "dis-hyd-flood-01"
    affected_camps: Optional[List[str]] = None
    available_warehouses: Optional[List[str]] = None
    priority_weights: Optional[Dict[str, float]] = None


@router.post("/optimization/allocate")
async def api_optimize_allocation(
    payload: OptAllocReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("optimization:run")),
):
    res = await optimize_resource_allocation(
        db,
        disaster_id=payload.disaster_id,
        affected_camps=payload.affected_camps,
        available_warehouses=payload.available_warehouses,
        priority_weights=payload.priority_weights,
    )
    await db.commit()
    return res


@router.post("/optimization/vrptw")
async def api_optimize_vrptw(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("optimization:run")),
):
    res = await optimize_vehicle_assignment(db)
    await db.commit()
    return res


class SimScenarioReq(BaseModel):
    disaster_id: str = "dis-hyd-flood-01"
    demand_multiplier: float = 1.35
    supply_multiplier: float = 0.85
    vehicle_capacity: Optional[float] = None


@router.post("/optimization/simulate")
async def api_simulate_scenario(
    payload: SimScenarioReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("optimization:run")),
):
    res = await simulate_relief_scenario(
        db,
        disaster_id=payload.disaster_id,
        scenario_parameters={"demand_multiplier": payload.demand_multiplier, "supply_multiplier": payload.supply_multiplier},
        vehicle_capacity=payload.vehicle_capacity,
    )
    await db.commit()
    return res


@router.get("/routes")
async def api_list_routes(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(Route).order_by(Route.created_at.desc()).limit(30))).scalars().all())
    return [
        {
            "route_id": r.id,
            "disaster_id": r.disaster_id,
            "origin_label": r.origin_label,
            "destination_label": r.destination_label,
            "distance_km": r.distance_km,
            "estimated_duration": r.estimated_duration_min,
            "known_hazards": r.known_hazards,
            "road_closures": r.road_closures,
            "route_confidence": r.route_confidence,
            "verification_required": r.verification_required,
            "status": r.status,
            "is_alternative": r.is_alternative,
            "route_geometry": r.route_geojson,
            "data_freshness": r.data_freshness.isoformat(),
            "is_simulated": r.is_simulated,
        }
        for r in rows
    ]


class FindRouteReq(BaseModel):
    origin: Dict[str, Any]
    destination: Dict[str, Any]
    vehicle_type: str = "heavy_truck"
    disaster_id: Optional[str] = "dis-hyd-flood-01"


@router.post("/routes/find")
async def api_find_routes(
    payload: FindRouteReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("route:read")),
):
    routes = await find_safe_routes(
        db,
        origin=payload.origin,
        destination=payload.destination,
        vehicle_type=payload.vehicle_type,
        disaster_id=payload.disaster_id,
    )
    await db.commit()
    return routes


class RecalcRouteReq(BaseModel):
    vehicle_id: str
    current_location: Dict[str, float]
    destination: Dict[str, Any]
    updated_hazards: Optional[List[Dict[str, Any]]] = None
    reason: str = "Operator requested hazard detour"


@router.post("/routes/recalculate")
async def api_recalc_route(
    payload: RecalcRouteReq,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("route:write")),
):
    res = await recalculate_route(
        db,
        vehicle_id=payload.vehicle_id,
        current_location=payload.current_location,
        destination=payload.destination,
        updated_hazards=payload.updated_hazards,
        reason=payload.reason,
    )
    await db.commit()
    return res


# --- Fleet & Deliveries ---
@router.get("/vehicles")
async def api_vehicles(
    vehicle_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    return await get_vehicle_locations(db, vehicle_id=vehicle_id)


class VehicleStatusReq(BaseModel):
    status: str
    location: Optional[Dict[str, float]] = None
    incident_details: Optional[str] = None


@router.post("/vehicles/{vehicle_id}/status")
async def api_update_vehicle_status(
    vehicle_id: str,
    payload: VehicleStatusReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("fleet:write")),
):
    res = await update_vehicle_status(
        db,
        vehicle_id=vehicle_id,
        status=payload.status,
        location=payload.location,
        incident_details=payload.incident_details,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


@router.get("/deliveries")
async def api_list_deliveries(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    deliveries = list((await db.execute(select(Delivery).order_by(Delivery.created_at.desc()))).scalars().all())
    out = []
    for d in deliveries:
        out.append(await track_delivery(db, d.id))
    return out


class IncidentReq(BaseModel):
    incident_type: str
    location: Dict[str, float]
    description: str


@router.post("/deliveries/{delivery_id}/incident")
async def api_report_incident(
    delivery_id: str,
    payload: IncidentReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("delivery:write")),
):
    res = await report_delivery_incident(
        db,
        delivery_id=delivery_id,
        incident_type=payload.incident_type,
        location=payload.location,
        description=payload.description,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


class ConfirmDelReq(BaseModel):
    received_quantity: int
    recipient_id: str
    evidence_reference: str


@router.post("/deliveries/{delivery_id}/confirm")
async def api_confirm_delivery(
    delivery_id: str,
    payload: ConfirmDelReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("delivery:confirm")),
):
    res = await confirm_delivery(
        db,
        delivery_id=delivery_id,
        received_quantity=payload.received_quantity,
        recipient_id=payload.recipient_id,
        evidence_reference=payload.evidence_reference,
        actor_role=user.role,
    )
    await db.commit()
    return res


# --- Orders & Approvals ---
@router.get("/orders")
async def api_list_orders(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    orders = list((await db.execute(select(ReliefOrder).order_by(ReliefOrder.created_at.desc()))).scalars().all())
    res = []
    for o in orders:
        items = list((await db.execute(select(OrderItem, Product).join(Product, OrderItem.product_id == Product.id).where(OrderItem.order_id == o.id))).all())
        res.append(
            {
                "order_id": o.id,
                "order_number": o.order_number,
                "disaster_id": o.disaster_id,
                "warehouse_id": o.warehouse_id,
                "destination_camp_id": o.destination_camp_id,
                "total_cost": o.total_cost,
                "delivery_priority": o.delivery_priority,
                "status": o.status,
                "approval_required": o.approval_required,
                "created_by": o.created_by,
                "created_at": o.created_at.isoformat(),
                "items": [{"product_id": p.id, "name": p.name, "quantity": it.quantity, "subtotal": it.subtotal} for it, p in items],
            }
        )
    return res


class CreateOrderReq(BaseModel):
    warehouse_id: str
    destination_camp_id: str
    items: List[str]
    quantities: List[int]
    delivery_priority: str = "high"
    supplier_id: Optional[str] = None
    disaster_id: Optional[str] = None
    justification: str = "Operator created relief supply order"


@router.post("/orders")
async def api_create_order(
    payload: CreateOrderReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("order:create")),
):
    order_res = await create_relief_order(
        db,
        warehouse_id=payload.warehouse_id,
        destination_camp_id=payload.destination_camp_id,
        items=payload.items,
        quantities=payload.quantities,
        delivery_priority=payload.delivery_priority,
        supplier_id=payload.supplier_id,
        disaster_id=payload.disaster_id,
        created_by=user.email,
        actor_role=user.role,
    )
    apr_res = await request_order_approval(
        db,
        order_id=order_res["order_id"],
        requested_by=user.email,
        justification=payload.justification,
    )
    await db.commit()
    return {**order_res, "approval": apr_res}


@router.get("/approvals")
async def api_list_approvals(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(Approval).order_by(Approval.requested_at.desc()))).scalars().all())
    return [
        {
            "approval_id": a.id,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "order_id": a.order_id,
            "workflow_thread_id": a.workflow_thread_id,
            "action_type": a.action_type,
            "requested_by": a.requested_by,
            "justification": a.justification,
            "approval_status": a.status,
            "reviewed_by": a.reviewed_by,
            "decision_notes": a.decision_notes,
            "requested_at": a.requested_at.isoformat(),
            "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
        }
        for a in rows
    ]


@router.post("/approvals/{approval_id}/decision")
async def api_decide_approval(
    approval_id: str,
    payload: ApprovalDecisionIn,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("order:approve")),
):
    decision = await review_approval(
        db,
        approval_id=approval_id,
        approved=payload.approved,
        reviewer_id=user.email,
        reviewer_role=user.role,
        decision_notes=payload.decision_notes,
    )
    await db.commit()

    workflow_res = None
    if decision.get("workflow_thread_id"):
        workflow_res = await resume_emergency_workflow(
            thread_id=decision["workflow_thread_id"],
            approved=payload.approved,
            decision_notes=payload.decision_notes,
        )
        if workflow_res.get("status") in ("already_resumed", "no_active_checkpoint") and payload.approved and decision.get("order_id"):
            exec_res = await execute_approved_order(
                db,
                order_id=decision["order_id"],
                approval_id=approval_id,
                actor_id=user.email,
                actor_role=user.role,
            )
            await db.commit()
            workflow_res = {**workflow_res, "direct_execution": exec_res}
    elif payload.approved and decision.get("order_id"):
        exec_res = await execute_approved_order(
            db,
            order_id=decision["order_id"],
            approval_id=approval_id,
            actor_id=user.email,
            actor_role=user.role,
        )
        await db.commit()
        workflow_res = {"direct_execution": exec_res}

    return {"approval": decision, "workflow_resumption": workflow_res}


class ExecuteOrderReq(BaseModel):
    approval_id: str


@router.post("/orders/{order_id}/execute")
async def api_execute_order(
    order_id: str,
    payload: ExecuteOrderReq,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_permission("order:execute")),
):
    res = await execute_approved_order(
        db,
        order_id=order_id,
        approval_id=payload.approval_id,
        actor_id=user.user_id,
        actor_role=user.role,
    )
    await db.commit()
    return res


# --- Multi-Agent LangGraph Workflow, MCP Explorer & Simulation ---
@router.post("/workflows/trigger")
async def api_trigger_workflow(
    payload: WorkflowTriggerIn,
    _user: CurrentUser = Depends(require_permission("agent:run")),
):
    return await start_emergency_workflow(
        disaster_id=payload.disaster_id,
        simulate_road_blockage=payload.simulate_road_blockage,
        idempotency_key=payload.idempotency_key,
    )


@router.get("/agents/executions")
async def api_agent_executions(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": e.id,
            "thread_id": e.thread_id,
            "disaster_id": e.disaster_id,
            "agent_name": e.agent_name,
            "step_name": e.step_name,
            "status": e.status,
            "input_summary": e.input_summary,
            "output_summary": e.output_summary,
            "error_message": e.error_message,
            "duration_ms": e.duration_ms,
            "started_at": e.started_at.isoformat(),
            "completed_at": e.completed_at.isoformat() if e.completed_at else None,
        }
        for e in rows
    ]


@router.get("/agents/messages")
async def api_agent_messages(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(AgentMessage).order_by(AgentMessage.created_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": m.id,
            "thread_id": m.thread_id,
            "from_agent": m.from_agent,
            "to_agent": m.to_agent,
            "message_type": m.message_type,
            "payload": m.payload,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.get("/mcp/catalog")
async def api_mcp_catalog(_user: CurrentUser = Depends(get_current_user)):
    from mcp import Client

    async with Client(mcp_server) as client:
        tools = (await client.list_tools()).tools
        resources = (await client.list_resources()).resources
        prompts = (await client.list_prompts()).prompts

    return {
        "server_name": "RESQGRID MCP SERVER",
        "transports": ["streamable-http (/mcp)", "stdio"],
        "tools": [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": getattr(t, "input_schema", getattr(t, "inputSchema", {})),
            }
            for t in tools
        ],
        "resources": [
            {
                "uri": str(r.uri),
                "name": r.name,
                "description": r.description,
                "mime_type": getattr(r, "mime_type", getattr(r, "mimeType", "application/json")),
            }
            for r in resources
        ],
        "prompts": [
            {
                "name": p.name,
                "description": p.description,
                "arguments": [{"name": a.name, "required": a.required} for a in (p.arguments or [])],
            }
            for p in prompts
        ],
    }


@router.post("/mcp/invoke")
async def api_mcp_invoke(
    payload: MCPToolInvokeIn,
    user: CurrentUser = Depends(require_permission("mcp:invoke")),
):
    gw = AgentMCPGateway(agent_name="mcp_explorer_ui", caller_role=user.role, user_id=user.user_id)
    result = await gw.call_tool(payload.tool_name, payload.arguments)
    return {"tool_name": payload.tool_name, "result": result}


@router.get("/mcp/logs")
async def api_mcp_logs(
    limit: int = 80,
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    rows = list((await db.execute(select(MCPToolLog).order_by(MCPToolLog.created_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": l.id,
            "tool_name": l.tool_name,
            "caller_agent": l.caller_agent,
            "caller_user_id": l.caller_user_id,
            "caller_role": l.caller_role,
            "request_params": l.request_params,
            "response_summary": l.response_summary,
            "status": l.status,
            "error_message": l.error_message,
            "duration_ms": l.duration_ms,
            "created_at": l.created_at.isoformat(),
        }
        for l in rows
    ]


@router.post("/simulation/tick")
async def api_simulation_tick(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    res = await advance_gps_simulation_tick(db)
    await db.commit()
    return res


@router.post("/simulation/seed")
async def api_simulation_seed(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("simulation:run")),
):
    res = await initialize_demo_data(db)
    await db.commit()
    return res
