from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from app.database.session import session_scope
from app.mcp.auth.guard import get_current_caller
from app.services.order_delivery_service import (
    confirm_delivery,
    create_relief_order,
    execute_approved_order,
    report_delivery_incident,
    request_order_approval,
    track_delivery,
)
from app.services.routing_fleet_service import (
    assign_vehicle,
    find_safe_routes,
    get_vehicle_locations,
    recalculate_route,
    update_vehicle_status,
)


def register_routing_order_delivery_tools(mcp: MCPServer) -> None:
    """Register Domain G (Routes), H (Fleet), I (Orders), and J (Delivery) MCP tools (Tools 18-28)."""

    @mcp.tool(
        name="find_safe_routes",
        description="Find feasible delivery routes avoiding known hazard zones and road closures, reporting route confidence and verification requirements.",
    )
    async def tool_find_safe_routes(
        origin: Dict[str, Any],
        destination: Dict[str, Any],
        vehicle_type: str = "heavy_truck",
        hazard_zones: Optional[List[Dict[str, Any]]] = None,
        road_closures: Optional[List[Dict[str, Any]]] = None,
        disaster_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            routes = await find_safe_routes(
                db,
                origin=origin,
                destination=destination,
                vehicle_type=vehicle_type,
                hazard_zones=hazard_zones,
                road_closures=road_closures,
                disaster_id=disaster_id,
            )
            return {"routes": routes, "count": len(routes)}

    @mcp.tool(
        name="recalculate_route",
        description="Recalculate delivery routes after a road closure, vehicle incident, or newly reported flood hazard.",
    )
    async def tool_recalculate_route(
        vehicle_id: str,
        current_location: Dict[str, float],
        destination: Dict[str, Any],
        updated_hazards: Optional[List[Dict[str, Any]]] = None,
        reason: str = "Updated hazard or road closure report",
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await recalculate_route(
                db,
                vehicle_id=vehicle_id,
                current_location=current_location,
                destination=destination,
                updated_hazards=updated_hazards,
                reason=reason,
            )

    @mcp.tool(
        name="get_vehicle_locations",
        description="Retrieve live or simulated GPS vehicle coordinates, speed, and operational status.",
    )
    async def tool_get_vehicle_locations(
        vehicle_id: Optional[str] = None,
        region: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            vehicles = await get_vehicle_locations(db, vehicle_id=vehicle_id, region=region)
            return {"vehicles": vehicles, "count": len(vehicles)}

    @mcp.tool(
        name="update_vehicle_status",
        description="Update the operational status and latest GPS position of a relief fleet vehicle.",
    )
    async def tool_update_vehicle_status(
        vehicle_id: str,
        status: str,
        location: Optional[Dict[str, float]] = None,
        incident_details: Optional[str] = None,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await update_vehicle_status(
                db,
                vehicle_id=vehicle_id,
                status=status,
                location=location,
                incident_details=incident_details,
                actor_id=caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="assign_vehicle",
        description="Assign an available vehicle to an approved relief delivery.",
    )
    async def tool_assign_vehicle(vehicle_id: str, delivery_id: str) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await assign_vehicle(
                db,
                vehicle_id=vehicle_id,
                delivery_id=delivery_id,
                actor_id=caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="create_relief_order",
        description="Create a proposed relief supply order requiring human approval before execution.",
    )
    async def tool_create_relief_order(
        warehouse_id: str,
        destination_camp_id: str,
        items: List[str],
        quantities: List[int],
        delivery_priority: str = "high",
        supplier_id: Optional[str] = None,
        disaster_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await create_relief_order(
                db,
                warehouse_id=warehouse_id,
                destination_camp_id=destination_camp_id,
                items=items,
                quantities=quantities,
                delivery_priority=delivery_priority,
                supplier_id=supplier_id,
                disaster_id=disaster_id,
                idempotency_key=idempotency_key,
                created_by=caller.caller_agent or caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="request_order_approval",
        description="Submit a proposed relief order for authorized human emergency manager approval.",
    )
    async def tool_request_order_approval(
        order_id: str,
        requested_by: str,
        justification: str,
        workflow_thread_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await request_order_approval(
                db,
                order_id=order_id,
                requested_by=requested_by,
                justification=justification,
                workflow_thread_id=workflow_thread_id,
            )

    @mcp.tool(
        name="execute_approved_order",
        description="Execute a relief order ONLY after verifying an approved human approval record. Never bypasses approvals.",
    )
    async def tool_execute_approved_order(order_id: str, approval_id: str) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await execute_approved_order(
                db,
                order_id=order_id,
                approval_id=approval_id,
                actor_id=caller.caller_agent or caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="track_delivery",
        description="Retrieve real-time or simulated progress, vehicle coordinates, ETA, and delays for a delivery.",
    )
    async def tool_track_delivery(delivery_id: str) -> Dict[str, Any]:
        async with session_scope() as db:
            return await track_delivery(db, delivery_id=delivery_id)

    @mcp.tool(
        name="report_delivery_incident",
        description="Record a delivery road blockage, flood surge, or delay and automatically trigger route recalculation.",
    )
    async def tool_report_delivery_incident(
        delivery_id: str,
        incident_type: str,
        location: Dict[str, float],
        description: str,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await report_delivery_incident(
                db,
                delivery_id=delivery_id,
                incident_type=incident_type,
                location=location,
                description=description,
                actor_id=caller.caller_agent or caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="confirm_delivery",
        description="Record authorized recipient confirmation of relief supplies received with evidence reference.",
    )
    async def tool_confirm_delivery(
        delivery_id: str,
        received_quantity: int,
        recipient_id: str,
        evidence_reference: str,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await confirm_delivery(
                db,
                delivery_id=delivery_id,
                received_quantity=received_quantity,
                recipient_id=recipient_id,
                evidence_reference=evidence_reference,
                actor_role=caller.caller_role,
            )
