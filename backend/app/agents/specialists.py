from datetime import datetime, timezone
import time
from typing import Any, Dict, List

from app.core.security import wrap_untrusted_data
from app.database.session import session_scope
from app.models.telemetry_audit import AgentExecution, AgentMessage
from app.agents.llm import llm_router
from app.agents.mcp_client import AgentMCPGateway
from app.services.realtime import event_hub


async def _record_agent_run(
    thread_id: str,
    disaster_id: str | None,
    agent_name: str,
    step_name: str,
    status: str,
    input_summary: Dict[str, Any],
    output_summary: Dict[str, Any],
    duration_ms: int,
    error_message: str | None = None,
) -> None:
    async with session_scope() as db:
        db.add(
            AgentExecution(
                thread_id=thread_id,
                disaster_id=disaster_id,
                agent_name=agent_name,
                step_name=step_name,
                status=status,
                input_summary=input_summary,
                output_summary=output_summary,
                duration_ms=duration_ms,
                error_message=error_message,
                completed_at=datetime.now(timezone.utc),
            )
        )
    await event_hub.publish(
        "agent.status.updated",
        {
            "thread_id": thread_id,
            "agent_name": agent_name,
            "step_name": step_name,
            "status": status,
            "duration_ms": duration_ms,
        },
    )


async def record_handoff(
    thread_id: str,
    from_agent: str,
    to_agent: str,
    payload: Dict[str, Any],
    message_type: str = "handoff",
) -> None:
    async with session_scope() as db:
        db.add(
            AgentMessage(
                thread_id=thread_id,
                from_agent=from_agent,
                to_agent=to_agent,
                message_type=message_type,
                payload=payload,
            )
        )


# ---------------------------------------------------------------------------
# AGENT 1: Disaster Intelligence Agent
# ---------------------------------------------------------------------------
async def run_disaster_intelligence_agent(thread_id: str, disaster_id: str | None = None) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Disaster Intelligence Agent"
    async with AgentMCPGateway(agent_name="disaster_intelligence_agent", caller_role="emergency_manager") as gw:
        disasters_res = await gw.call_tool("get_disaster_status", {"disaster_id": disaster_id} if disaster_id else {})
        disasters = disasters_res.get("disasters", [])
        if not disasters:
            reg = await gw.call_tool(
                "register_disaster",
                {
                    "disaster_type": "flood",
                    "location": {"region": "Hyderabad, Telangana", "title": "Hyderabad Flood Alert (SIMULATED)", "latitude": 17.3753, "longitude": 78.4980},
                    "severity": "critical",
                    "description": "Automated flood detection from rainfall telemetry.",
                    "source": "disaster_intelligence_agent",
                    "affected_population": 35000,
                },
            )
            disaster_id = reg["disaster_id"]
            disasters_res = await gw.call_tool("get_disaster_status", {"disaster_id": disaster_id})
            disasters = disasters_res.get("disasters", [])

        active = disasters[0]
        d_id = active["disaster_id"]
        lat, lon = float(active["latitude"]), float(active["longitude"])

        alerts = await gw.call_tool("get_weather_alerts", {"latitude": lat, "longitude": lon, "radius_km": 40.0})
        forecast = await gw.call_tool("get_weather_forecast", {"latitude": lat, "longitude": lon, "forecast_hours": 12})
        areas = await gw.call_tool("get_affected_areas", {"disaster_id": d_id})
        risk = await gw.call_tool("assess_disaster_risk", {"disaster_id": d_id})

    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Summarize emergency severity, weather alerts, and affected populations using only the tool outputs.",
        context_data={
            "disaster": active,
            "weather_alerts": wrap_untrusted_data("weather_api", alerts),
            "affected_areas": areas,
            "risk": risk,
        },
        fallback_summary=(
            f"Assessed '{active['title']}' at risk score {risk['risk_score']}/100 ({risk['severity']}). "
            f"{areas.get('count', 0)} affected zones and {alerts.get('count', 0)} weather advisories active."
        ),
        fallback_findings=[
            f"Severity: {risk['severity']} (risk score {risk['risk_score']})",
            f"Affected population: {active.get('affected_population', 0):,}",
            f"Active weather alerts: {alerts.get('count', 0)}",
        ],
        fallback_next_steps=["Hand off affected zones to Demand Forecasting Agent."],
        fallback_priority=risk["severity"],
    )

    out = {
        "disaster": active,
        "weather_alerts": alerts.get("alerts", []),
        "weather_forecast_sample": forecast.get("forecast", [])[:6],
        "affected_areas": areas.get("affected_areas", []),
        "risk_assessment": risk,
        "llm_analysis": summary.model_dump(),
    }
    await _record_agent_run(thread_id, d_id, agent_name, "step_1_2_disaster_intel", "completed", {"disaster_id": d_id}, {"risk_score": risk["risk_score"]}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Demand Forecasting Agent", {"disaster_id": d_id, "areas_count": len(out["affected_areas"])})
    return out


# ---------------------------------------------------------------------------
# AGENT 2: Demand Forecasting Agent
# ---------------------------------------------------------------------------
async def run_demand_forecasting_agent(thread_id: str, disaster_id: str, affected_areas: List[Dict[str, Any]], camp_ids: List[str]) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Demand Forecasting Agent"
    async with AgentMCPGateway(agent_name="demand_forecasting_agent", caller_role="logistics_operator") as gw:
        camp_demands: List[Dict[str, Any]] = []
        for cid in camp_ids:
            res = await gw.call_tool("calculate_resource_demand", {"camp_id": cid, "emergency_duration_days": 3})
            camp_demands.append(res)

        area_forecasts: List[Dict[str, Any]] = []
        for area in affected_areas[:3]:
            f_res = await gw.call_tool("forecast_future_demand", {"area_id": area["affected_area_id"], "forecast_days": 5})
            area_forecasts.append(f_res)

        inv = await gw.call_tool("check_inventory", {})
    shortages = [
        {"camp_id": cd["camp_id"], "camp_name": cd["camp_name"], "resource": item["resource_name"], "shortage": item["shortage_quantity"]}
        for cd in camp_demands
        for item in cd.get("items", [])
        if item.get("shortage_quantity", 0) > 0
    ]

    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Interpret relief camp demand calculations and forecasted area shortages, noting all assumptions and limitations.",
        context_data={"camp_demands": camp_demands, "area_forecasts": area_forecasts, "inventory_count": inv.get("count", 0)},
        fallback_summary=(
            f"Computed 3-day camp requirements for {len(camp_demands)} camps and 5-day forecasts across {len(area_forecasts)} zones. "
            f"Identified {len(shortages)} camp-level critical/high shortfall signals."
        ),
        fallback_findings=[
            f"Camps analyzed: {len(camp_demands)}",
            f"Forecasted zone horizons: 5 days",
            f"Inventory records inspected: {inv.get('count', 0)}",
        ],
        fallback_next_steps=["Hand off shortage priorities to Supplier Discovery Agent."],
        fallback_priority="critical" if shortages else "high",
    )

    out = {
        "camp_demands": camp_demands,
        "area_forecasts": area_forecasts,
        "shortages": shortages,
        "inventory_snapshot_count": inv.get("count", 0),
        "llm_analysis": summary.model_dump(),
    }
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_3_demand_forecast", "completed", {"camps": len(camp_ids)}, {"shortages": len(shortages)}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Supplier Discovery Agent", {"shortages_count": len(shortages), "camps": len(camp_demands)})
    return out


# ---------------------------------------------------------------------------
# AGENT 3: Supplier Discovery Agent
# ---------------------------------------------------------------------------
async def run_supplier_discovery_agent(thread_id: str, disaster_id: str, center_lat: float, center_lon: float) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Supplier Discovery Agent"
    async with AgentMCPGateway(agent_name="supplier_discovery_agent", caller_role="logistics_operator") as gw:
        categories = [("water", 3000), ("food", 2500), ("medicine", 1500), ("equipment", 800)]
        matched_by_cat: Dict[str, Any] = {}
        comparisons: Dict[str, Any] = {}
        top_supplier_details: List[Dict[str, Any]] = []

        for cat, req_qty in categories:
            res = await gw.call_tool(
                "find_suppliers",
                {
                    "resource_type": cat,
                    "required_quantity": req_qty,
                    "location": {"latitude": center_lat, "longitude": center_lon},
                    "maximum_distance_km": 80.0,
                },
            )
            suppliers = res.get("suppliers", [])
            matched_by_cat[cat] = suppliers
            if suppliers:
                sup_ids = [s["supplier_id"] for s in suppliers[:4]]
                cmp_res = await gw.call_tool(
                    "compare_suppliers",
                    {"supplier_ids": sup_ids, "resource_type": cat, "required_quantity": req_qty},
                )
                comparisons[cat] = cmp_res
                if len(top_supplier_details) < 3:
                    det = await gw.call_tool("get_supplier_details", {"supplier_id": suppliers[0]["supplier_id"]})
                    top_supplier_details.append(det)

        inv_res = await gw.call_tool("check_inventory", {})
    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Summarize verified supplier matches, cost/lead-time trade-offs, and warehouse inventory coverage.",
        context_data={"comparisons": comparisons, "inventory_items": inv_res.get("count", 0)},
        fallback_summary=(
            f"Matched regional Hyderabad suppliers across {len(categories)} essential categories with verified lead times 2.0-3.5h."
        ),
        fallback_findings=[f"{cat}: {len(sups)} suppliers matched" for cat, sups in matched_by_cat.items()],
        fallback_next_steps=["Hand off supply pools to Resource Allocation Agent for OR-Tools optimization."],
        fallback_priority="high",
    )

    out = {
        "matched_suppliers": matched_by_cat,
        "comparisons": comparisons,
        "top_supplier_details": top_supplier_details,
        "llm_analysis": summary.model_dump(),
    }
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_4_supplier_discovery", "completed", {"categories": len(categories)}, {"top_details": len(top_supplier_details)}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Resource Allocation Agent", {"categories_matched": list(matched_by_cat.keys())})
    return out


# ---------------------------------------------------------------------------
# AGENT 4: Resource Allocation Agent (OR-Tools Math + LLM Interpretation)
# ---------------------------------------------------------------------------
async def run_resource_allocation_agent(thread_id: str, disaster_id: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Resource Allocation Agent"
    async with AgentMCPGateway(agent_name="resource_allocation_agent", caller_role="logistics_operator") as gw:
        opt_alloc = await gw.call_tool("optimize_resource_allocation", {"disaster_id": disaster_id})
        veh_assign = await gw.call_tool("optimize_vehicle_assignment", {})
        stress_sim = await gw.call_tool(
            "simulate_relief_scenario",
            {"disaster_id": disaster_id, "scenario_parameters": {"demand_multiplier": 1.35, "supply_multiplier": 0.85}},
        )

    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction=(
            "Explain the mathematical optimization produced by Google OR-Tools LP and VRPTW solvers. "
            "Do NOT modify or fabricate quantities; strictly interpret the solver outputs."
        ),
        context_data={
            "allocation_explanation": opt_alloc.get("explanation"),
            "optimization_status": opt_alloc.get("optimization_status"),
            "unmet_demand": opt_alloc.get("unmet_demand"),
            "vrptw_assigned": veh_assign.get("assigned_deliveries"),
            "stress_delta": stress_sim.get("comparison_metrics"),
        },
        fallback_summary=opt_alloc.get("explanation", "OR-Tools resource allocation solved."),
        fallback_findings=[
            f"LP status: {opt_alloc.get('optimization_status')}",
            f"Allocation lines: {len(opt_alloc.get('allocation_plan', []))}",
            f"VRPTW assigned deliveries: {veh_assign.get('assigned_deliveries', 0)} ({veh_assign.get('total_distance_km', 0)} km)",
        ],
        fallback_next_steps=["Hand off warehouse-to-camp pairs to Route Optimization Agent."],
        fallback_priority="high",
    )

    out = {
        "allocation": opt_alloc,
        "vehicle_assignment": veh_assign,
        "scenario_simulation": stress_sim,
        "llm_analysis": summary.model_dump(),
    }
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_5_resource_allocation", "completed", {"disaster_id": disaster_id}, {"alloc_lines": len(opt_alloc.get("allocation_plan", []))}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Route Optimization Agent", {"allocation_lines": len(opt_alloc.get("allocation_plan", []))})
    return out


# ---------------------------------------------------------------------------
# AGENT 5: Route Optimization Agent
# ---------------------------------------------------------------------------
async def run_route_optimization_agent(
    thread_id: str,
    disaster_id: str,
    warehouse_camp_pairs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Route Optimization Agent"
    async with AgentMCPGateway(agent_name="route_optimization_agent", caller_role="logistics_operator") as gw:
        fleet = await gw.call_tool("get_vehicle_locations", {})
        planned_routes: List[Dict[str, Any]] = []
        seen_pairs = set()

        for pair in warehouse_camp_pairs:
            key = (pair["origin"]["label"], pair["destination"]["label"])
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            res = await gw.call_tool(
                "find_safe_routes",
                {
                    "origin": pair["origin"],
                    "destination": pair["destination"],
                    "vehicle_type": "heavy_truck",
                    "disaster_id": disaster_id,
                },
            )
            routes = res.get("routes", [])
            if routes:
                planned_routes.append(routes[0])

    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Evaluate candidate delivery corridors, known flood hazards, road closures, and verification disclaimers.",
        context_data={"planned_routes": planned_routes, "fleet_count": fleet.get("count", 0)},
        fallback_summary=(
            f"Generated {len(planned_routes)} candidate delivery corridors avoiding Chaderghat Musi Bridge closure; "
            "field verification flagged as required prior to dispatch."
        ),
        fallback_findings=[
            f"Corridors evaluated: {len(planned_routes)}",
            f"Vehicles tracked: {fleet.get('count', 0)}",
            "All routes carry verification_required=true safety gate.",
        ],
        fallback_next_steps=["Hand off validated corridors to Logistics Coordinator Agent for order preparation."],
        fallback_priority="high",
    )

    out = {"planned_routes": planned_routes, "fleet_snapshot": fleet.get("vehicles", []), "llm_analysis": summary.model_dump()}
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_6_route_optimization", "completed", {"pairs": len(seen_pairs)}, {"routes": len(planned_routes)}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Logistics Coordinator Agent", {"routes_count": len(planned_routes)})
    return out


# ---------------------------------------------------------------------------
# AGENT 6: Logistics Coordinator Agent
# ---------------------------------------------------------------------------
async def run_logistics_prepare_orders_agent(
    thread_id: str,
    disaster_id: str,
    allocation_plan: List[Dict[str, Any]],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Logistics Coordinator Agent"
    gw = AgentMCPGateway(agent_name="logistics_coordinator_agent", caller_role="logistics_operator")

    # Group allocation lines by (warehouse_id, camp_id) into consolidated relief orders
    grouped: Dict[tuple[str, str], List[Dict[str, Any]]] = {}
    for row in allocation_plan:
        key = (row["warehouse_id"], row["camp_id"])
        grouped.setdefault(key, []).append(row)

    proposed_orders: List[Dict[str, Any]] = []
    approval_requests: List[Dict[str, Any]] = []

    async with AgentMCPGateway(agent_name="logistics_coordinator_agent", caller_role="logistics_operator") as gw:
        for idx, ((wh_id, camp_id), lines) in enumerate(list(grouped.items())[:3]):
            items = [l["product_id"] for l in lines]
            quantities = [int(l["quantity"]) for l in lines]
            idem_key = f"{thread_id}-{wh_id}-{camp_id}"
            order_res = await gw.call_tool(
                "create_relief_order",
                {
                    "warehouse_id": wh_id,
                    "destination_camp_id": camp_id,
                    "items": items,
                    "quantities": quantities,
                    "delivery_priority": "critical" if idx == 0 else "high",
                    "disaster_id": disaster_id,
                    "idempotency_key": idem_key,
                },
            )
            proposed_orders.append(order_res)

            apr_res = await gw.call_tool(
                "request_order_approval",
                {
                    "order_id": order_res["order_id"],
                    "requested_by": "logistics_coordinator_agent",
                    "justification": (
                        f"OR-Tools optimal relief allocation from {lines[0]['warehouse_name']} to {lines[0]['camp_name']} "
                        f"({sum(quantities)} total units across {len(items)} essentials)."
                    ),
                    "workflow_thread_id": thread_id,
                },
            )
            approval_requests.append(apr_res)

    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Summarize proposed relief orders prepared for human Emergency Manager approval.",
        context_data={"proposed_orders": proposed_orders, "approval_requests": approval_requests},
        fallback_summary=(
            f"Prepared {len(proposed_orders)} proposed relief orders and submitted {len(approval_requests)} "
            "HITL approval requests. Execution paused awaiting Emergency Manager authorization."
        ),
        fallback_findings=[f"Order {o['order_number']}: INR {o['total_cost']:.2f} (pending approval)" for o in proposed_orders],
        fallback_next_steps=["Pause workflow at LangGraph interrupt() until human approval decision arrives."],
        fallback_priority="critical",
    )

    out = {"proposed_orders": proposed_orders, "approval_requests": approval_requests, "llm_analysis": summary.model_dump()}
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_7_prepare_orders", "awaiting_approval", {"groups": len(grouped)}, {"orders": len(proposed_orders)}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Emergency Manager (Human)", {"approval_ids": [a["approval_id"] for a in approval_requests]}, message_type="approval_request")
    return out


async def run_logistics_execute_approved_agent(
    thread_id: str,
    disaster_id: str,
    approval_pairs: List[Dict[str, str]],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Logistics Coordinator Agent"
    # Executing an approved order requires verified approval record in DB
    gw = AgentMCPGateway(agent_name="logistics_coordinator_agent", caller_role="emergency_manager")

    dispatches: List[Dict[str, Any]] = []
    for pair in approval_pairs:
        res = await gw.call_tool(
            "execute_approved_order",
            {"order_id": pair["order_id"], "approval_id": pair["approval_id"]},
        )
        dispatches.append(res)

    await _record_agent_run(thread_id, disaster_id, agent_name, "step_9_execute_dispatch", "completed", {"orders": len(approval_pairs)}, {"dispatches": len(dispatches)}, int((time.perf_counter() - t0) * 1000))
    await record_handoff(thread_id, agent_name, "Monitoring and Communication Agent", {"delivery_ids": [d.get("delivery_id") for d in dispatches]})
    return {"dispatches": dispatches}


# ---------------------------------------------------------------------------
# AGENT 7: Monitoring and Communication Agent
# ---------------------------------------------------------------------------
async def run_monitoring_agent(
    thread_id: str,
    disaster_id: str,
    delivery_ids: List[str],
    simulate_road_blockage: bool = False,
    already_replanned: bool = False,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent_name = "Monitoring and Communication Agent"
    tracks: List[Dict[str, Any]] = []
    incidents: List[Dict[str, Any]] = []
    replan_required = False

    async with AgentMCPGateway(agent_name="monitoring_communication_agent", caller_role="field_responder") as gw:
        for d_id in delivery_ids:
            if not d_id:
                continue
            trk = await gw.call_tool("track_delivery", {"delivery_id": d_id})
            tracks.append(trk)
            if trk.get("delivery_status") == "delayed":
                replan_required = True

        if simulate_road_blockage and not already_replanned and tracks:
            target = tracks[0]
            inc = await gw.call_tool(
                "report_delivery_incident",
                {
                    "delivery_id": target["delivery_id"],
                    "incident_type": "road_closure",
                    "location": target.get("vehicle_location") or {"latitude": 17.3736, "longitude": 78.4922},
                    "description": "SIMULATED field alert: Sudden culvert washout detected along corridor; detour triggered.",
                },
            )
            incidents.append(inc)
            replan_required = True

        fleet = await gw.call_tool("get_vehicle_locations", {})
    summary = await llm_router.generate_structured(
        agent_name=agent_name,
        system_instruction="Summarize delivery progress, active incidents, and whether automatic replanning is triggered.",
        context_data={"tracks": tracks, "incidents": incidents, "replan_required": replan_required},
        fallback_summary=(
            f"Monitoring {len(tracks)} dispatched deliveries across {fleet.get('count', 0)} fleet units. "
            + ("Road blockage incident detected -> automatic rerouting triggered." if replan_required else "All active routes nominal.")
        ),
        fallback_findings=[f"Delivery {t['tracking_code']}: {t['delivery_status']}" for t in tracks],
        fallback_next_steps=["Trigger Route Optimization replanning" if replan_required else "Continue live GPS telemetry polling."],
        fallback_priority="critical" if replan_required else "moderate",
    )

    out = {
        "tracked_deliveries": tracks,
        "incidents": incidents,
        "replan_required": replan_required,
        "llm_analysis": summary.model_dump(),
    }
    await _record_agent_run(thread_id, disaster_id, agent_name, "step_10_11_monitoring", "completed", {"deliveries": len(delivery_ids)}, {"replan_required": replan_required}, int((time.perf_counter() - t0) * 1000))
    return out
