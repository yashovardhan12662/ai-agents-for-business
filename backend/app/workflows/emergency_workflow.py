import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional, TypedDict
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select

from app.agents.mcp_client import AgentMCPGateway
from app.agents.specialists import (
    record_handoff,
    run_disaster_intelligence_agent,
    run_demand_forecasting_agent,
    run_logistics_execute_approved_agent,
    run_logistics_prepare_orders_agent,
    run_monitoring_agent,
    run_resource_allocation_agent,
    run_route_optimization_agent,
    run_supplier_discovery_agent,
)
from app.database.session import session_scope
from app.models.disasters import ReliefCamp
from app.models.logistics import Approval
from app.models.supply_chain import Warehouse
from app.services.realtime import event_hub

logger = logging.getLogger("resqgrid.workflow")


class EmergencyWorkflowState(TypedDict, total=False):
    thread_id: str
    disaster_id: str
    simulate_road_blockage: bool
    disaster_assessment: Dict[str, Any]
    demand_plan: Dict[str, Any]
    supplier_matches: Dict[str, Any]
    allocation_plan: Dict[str, Any]
    route_plan: Dict[str, Any]
    order_prep: Dict[str, Any]
    human_decision: Dict[str, Any]
    dispatches: List[Dict[str, Any]]
    monitoring_report: Dict[str, Any]
    replan_required: bool
    replan_count: int
    status: str
    error: Optional[str]


async def _with_retry(coro_fn, retries: int = 2):
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await coro_fn()
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.3 * (attempt + 1))
    raise last_exc  # type: ignore[misc]


async def node_disaster_intel(state: EmergencyWorkflowState) -> Dict[str, Any]:
    res = await _with_retry(
        lambda: run_disaster_intelligence_agent(
            thread_id=state["thread_id"],
            disaster_id=state.get("disaster_id"),
        )
    )
    return {
        "disaster_id": res["disaster"]["disaster_id"],
        "disaster_assessment": res,
        "status": "disaster_assessed",
    }


async def node_demand_forecast(state: EmergencyWorkflowState) -> Dict[str, Any]:
    d_id = state["disaster_id"]
    async with session_scope() as db:
        camps = list((await db.execute(select(ReliefCamp.id).where(ReliefCamp.disaster_id == d_id))).scalars().all())
    areas = state.get("disaster_assessment", {}).get("affected_areas", [])
    res = await _with_retry(lambda: run_demand_forecasting_agent(state["thread_id"], d_id, areas, camps))
    return {"demand_plan": res, "status": "demand_forecasted"}


async def node_supplier_discovery(state: EmergencyWorkflowState) -> Dict[str, Any]:
    dis = state.get("disaster_assessment", {}).get("disaster", {})
    lat = float(dis.get("latitude", 17.3850))
    lon = float(dis.get("longitude", 78.4867))
    res = await _with_retry(lambda: run_supplier_discovery_agent(state["thread_id"], state["disaster_id"], lat, lon))
    return {"supplier_matches": res, "status": "suppliers_matched"}


async def node_resource_allocation(state: EmergencyWorkflowState) -> Dict[str, Any]:
    res = await _with_retry(lambda: run_resource_allocation_agent(state["thread_id"], state["disaster_id"]))
    return {"allocation_plan": res, "status": "resources_allocated"}


async def node_route_optimization(state: EmergencyWorkflowState) -> Dict[str, Any]:
    alloc_lines = state.get("allocation_plan", {}).get("allocation", {}).get("allocation_plan", [])
    async with session_scope() as db:
        whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
        camps = {c.id: c for c in (await db.execute(select(ReliefCamp))).scalars().all()}

    pairs: List[Dict[str, Any]] = []
    for line in alloc_lines:
        w = whs.get(line["warehouse_id"])
        c = camps.get(line["camp_id"])
        if w and c:
            pairs.append(
                {
                    "origin": {"label": w.name, "latitude": w.latitude, "longitude": w.longitude},
                    "destination": {"label": c.name, "latitude": c.latitude, "longitude": c.longitude},
                }
            )
    res = await _with_retry(lambda: run_route_optimization_agent(state["thread_id"], state["disaster_id"], pairs))
    return {"route_plan": res, "status": "routes_planned"}


async def node_prepare_orders(state: EmergencyWorkflowState) -> Dict[str, Any]:
    alloc_lines = state.get("allocation_plan", {}).get("allocation", {}).get("allocation_plan", [])
    res = await _with_retry(lambda: run_logistics_prepare_orders_agent(state["thread_id"], state["disaster_id"], alloc_lines))
    return {"order_prep": res, "status": "awaiting_human_approval"}


def node_human_approval_gate(state: EmergencyWorkflowState) -> Command[Literal["execute_dispatch", "rejected_end"]]:
    approvals = state.get("order_prep", {}).get("approval_requests", [])
    orders = state.get("order_prep", {}).get("proposed_orders", [])
    decision = interrupt(
        {
            "thread_id": state["thread_id"],
            "disaster_id": state["disaster_id"],
            "message": "Human Emergency Manager approval required before inventory reservation and vehicle dispatch.",
            "approval_requests": approvals,
            "proposed_orders": orders,
        }
    )
    approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
    if approved:
        return Command(
            update={"human_decision": decision if isinstance(decision, dict) else {"approved": True}, "status": "approved"},
            goto="execute_dispatch",
        )
    return Command(
        update={"human_decision": decision if isinstance(decision, dict) else {"approved": False}, "status": "rejected"},
        goto="rejected_end",
    )


async def node_execute_dispatch(state: EmergencyWorkflowState) -> Dict[str, Any]:
    approvals = state.get("order_prep", {}).get("approval_requests", [])
    pairs: List[Dict[str, str]] = []
    async with session_scope() as db:
        for a in approvals:
            apr = (await db.execute(select(Approval).where(Approval.id == a["approval_id"]))).scalar_one_or_none()
            if apr and apr.status == "approved" and apr.order_id:
                pairs.append({"order_id": apr.order_id, "approval_id": apr.id})

    res = await _with_retry(lambda: run_logistics_execute_approved_agent(state["thread_id"], state["disaster_id"], pairs))
    return {"dispatches": res.get("dispatches", []), "status": "dispatched"}


async def node_rejected_end(state: EmergencyWorkflowState) -> Dict[str, Any]:
    await event_hub.publish(
        "agent.status.updated",
        {
            "thread_id": state["thread_id"],
            "agent_name": "Emergency Manager (Human)",
            "step_name": "step_8_human_approval",
            "status": "rejected",
        },
    )
    return {"status": "halted_by_human_rejection"}


async def node_monitoring(state: EmergencyWorkflowState) -> Dict[str, Any]:
    delivery_ids = [d.get("delivery_id") for d in state.get("dispatches", []) if d.get("delivery_id")]
    replan_count = int(state.get("replan_count", 0))
    res = await run_monitoring_agent(
        thread_id=state["thread_id"],
        disaster_id=state["disaster_id"],
        delivery_ids=delivery_ids,
        simulate_road_blockage=bool(state.get("simulate_road_blockage", False)),
        already_replanned=replan_count > 0,
    )
    return {
        "monitoring_report": res,
        "replan_required": bool(res.get("replan_required", False)) and replan_count < 1,
        "status": "monitoring_active" if not res.get("replan_required") else "replanning_triggered",
    }


def route_after_monitoring(state: EmergencyWorkflowState) -> Literal["replan_routes", "__end__"]:
    if state.get("replan_required") and int(state.get("replan_count", 0)) < 1:
        return "replan_routes"
    return END


async def node_replan_routes(state: EmergencyWorkflowState) -> Dict[str, Any]:
    gw = AgentMCPGateway(agent_name="route_optimization_agent", caller_role="logistics_operator")
    tracks = state.get("monitoring_report", {}).get("tracked_deliveries", [])
    replanned: List[Dict[str, Any]] = []
    for t in tracks:
        if t.get("vehicle_id"):
            loc = t.get("vehicle_location") or {"latitude": 17.3736, "longitude": 78.4922}
            res = await gw.call_tool(
                "recalculate_route",
                {
                    "vehicle_id": t["vehicle_id"],
                    "current_location": loc,
                    "destination": {"label": "Malakpet Relief Camp", "latitude": 17.3728, "longitude": 78.5032},
                    "updated_hazards": [
                        {"type": "road_closure", "blocked": True, "latitude": loc["latitude"], "longitude": loc["longitude"], "radius_km": 1.0}
                    ],
                    "reason": "LangGraph automatic replanning following blockage/delay report",
                },
            )
            replanned.append(res)

    await record_handoff(
        state["thread_id"],
        "Route Optimization Agent",
        "Monitoring and Communication Agent",
        {"replanned_vehicles": len(replanned)},
        message_type="replan_complete",
    )
    return {
        "replan_count": int(state.get("replan_count", 0)) + 1,
        "replan_required": False,
        "status": "replanned_and_monitored",
    }


def build_emergency_workflow():
    builder = StateGraph(EmergencyWorkflowState)
    builder.add_node("disaster_intelligence", node_disaster_intel)
    builder.add_node("demand_forecasting", node_demand_forecast)
    builder.add_node("supplier_discovery", node_supplier_discovery)
    builder.add_node("resource_allocation", node_resource_allocation)
    builder.add_node("route_optimization", node_route_optimization)
    builder.add_node("prepare_orders", node_prepare_orders)
    builder.add_node("human_approval_gate", node_human_approval_gate)
    builder.add_node("execute_dispatch", node_execute_dispatch)
    builder.add_node("rejected_end", node_rejected_end)
    builder.add_node("monitoring", node_monitoring)
    builder.add_node("replan_routes", node_replan_routes)

    builder.add_edge(START, "disaster_intelligence")
    builder.add_edge("disaster_intelligence", "demand_forecasting")
    builder.add_edge("demand_forecasting", "supplier_discovery")
    builder.add_edge("supplier_discovery", "resource_allocation")
    builder.add_edge("resource_allocation", "route_optimization")
    builder.add_edge("route_optimization", "prepare_orders")
    builder.add_edge("prepare_orders", "human_approval_gate")
    builder.add_edge("execute_dispatch", "monitoring")
    builder.add_conditional_edges("monitoring", route_after_monitoring, {"replan_routes": "replan_routes", END: END})
    builder.add_edge("replan_routes", "monitoring")
    builder.add_edge("rejected_end", END)

    checkpointer = MemorySaver()
    return builder.compile(checkpointer=checkpointer)


emergency_graph = build_emergency_workflow()
_idempotency_threads: Dict[str, Dict[str, Any]] = {}


async def start_emergency_workflow(
    disaster_id: Optional[str] = None,
    simulate_road_blockage: bool = False,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    if idempotency_key and idempotency_key in _idempotency_threads:
        return _idempotency_threads[idempotency_key]

    thread_id = f"wf-{uuid.uuid4().hex[:10]}"
    config = {"configurable": {"thread_id": thread_id}}
    result = await emergency_graph.ainvoke(
        {
            "thread_id": thread_id,
            "disaster_id": disaster_id or "dis-hyd-flood-01",
            "simulate_road_blockage": simulate_road_blockage,
            "replan_count": 0,
        },
        config=config,
    )
    payload = {
        "thread_id": thread_id,
        "status": result.get("status", "awaiting_human_approval"),
        "disaster_id": result.get("disaster_id"),
        "proposed_orders": result.get("order_prep", {}).get("proposed_orders", []),
        "approval_requests": result.get("order_prep", {}).get("approval_requests", []),
        "allocation_summary": result.get("allocation_plan", {}).get("llm_analysis", {}),
        "route_summary": result.get("route_plan", {}).get("llm_analysis", {}),
        "interrupts": [str(i.value) for i in result.get("__interrupt__", [])] if "__interrupt__" in result else [],
    }
    if idempotency_key:
        _idempotency_threads[idempotency_key] = payload
    return payload


async def resume_emergency_workflow(thread_id: str, approved: bool, decision_notes: str = "") -> Dict[str, Any]:
    config = {"configurable": {"thread_id": thread_id}}
    state_snapshot = emergency_graph.get_state(config)
    if not state_snapshot or not state_snapshot.values:
        return {"thread_id": thread_id, "status": "no_active_checkpoint", "approved": approved}
    if "human_approval_gate" not in (state_snapshot.next or ()):
        return {"thread_id": thread_id, "status": "already_resumed", "approved": approved}

    result = await emergency_graph.ainvoke(
        Command(resume={"approved": approved, "decision_notes": decision_notes}),
        config=config,
    )
    return {
        "thread_id": thread_id,
        "status": result.get("status", "completed"),
        "dispatches": result.get("dispatches", []),
        "monitoring_report": result.get("monitoring_report", {}),
        "replan_count": result.get("replan_count", 0),
    }
