from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from app.database.session import session_scope
from app.mcp.auth.guard import get_current_caller
from app.services.optimization_service import (
    optimize_resource_allocation,
    optimize_vehicle_assignment,
    simulate_relief_scenario,
)
from app.services.supplier_inventory_service import (
    check_inventory,
    compare_suppliers,
    find_suppliers,
    get_supplier_details,
    reserve_inventory,
    update_inventory,
)


def register_supply_and_optimization_tools(mcp: MCPServer) -> None:
    """Register Domain D (Supplier), E (Inventory), and F (Optimization) MCP tools (Tools 9-17)."""

    @mcp.tool(
        name="find_suppliers",
        description="Find regional suppliers capable of supplying required resources within maximum_distance_km.",
    )
    async def tool_find_suppliers(
        resource_type: str,
        required_quantity: int,
        location: Dict[str, float],
        maximum_distance_km: float = 100.0,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            matches = await find_suppliers(
                db,
                resource_type=resource_type,
                required_quantity=required_quantity,
                location=location,
                maximum_distance_km=maximum_distance_km,
            )
            return {"suppliers": matches, "count": len(matches)}

    @mcp.tool(
        name="compare_suppliers",
        description="Compare candidate suppliers by availability, cost, lead time, reliability, and verification status.",
    )
    async def tool_compare_suppliers(
        supplier_ids: List[str],
        resource_type: str,
        required_quantity: int,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await compare_suppliers(
                db,
                supplier_ids=supplier_ids,
                resource_type=resource_type,
                required_quantity=required_quantity,
            )

    @mcp.tool(
        name="get_supplier_details",
        description="Retrieve detailed supplier profile, address, inventory, verification status, and operating status.",
    )
    async def tool_get_supplier_details(supplier_id: str) -> Dict[str, Any]:
        caller = get_current_caller()
        can_view_contact = caller.caller_role in ("admin", "emergency_manager", "logistics_operator")
        async with session_scope() as db:
            return await get_supplier_details(db, supplier_id=supplier_id, include_sensitive_contact=can_view_contact)

    @mcp.tool(
        name="check_inventory",
        description="Retrieve current inventory availability, reserved quantities, expiry dates, and stock status.",
    )
    async def tool_check_inventory(
        supplier_id: Optional[str] = None,
        warehouse_id: Optional[str] = None,
        resource_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            items = await check_inventory(
                db, supplier_id=supplier_id, warehouse_id=warehouse_id, resource_type=resource_type
            )
            return {"items": items, "count": len(items)}

    @mcp.tool(
        name="reserve_inventory",
        description="Transactionally reserve inventory for a relief order, preventing overselling via atomic stock locking.",
    )
    async def tool_reserve_inventory(
        supplier_id: str,
        resource_id: str,
        quantity: int,
        relief_order_id: str,
        warehouse_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await reserve_inventory(
                db,
                supplier_id=supplier_id or None,
                warehouse_id=warehouse_id,
                resource_id=resource_id,
                quantity=quantity,
                relief_order_id=relief_order_id,
                actor_id=caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="update_inventory",
        description="Update warehouse inventory quantities after dispatch, restock, or adjustment transactions.",
    )
    async def tool_update_inventory(
        warehouse_id: str,
        resource_id: str,
        quantity_change: int,
        transaction_type: str,
        reference_id: str,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await update_inventory(
                db,
                warehouse_id=warehouse_id,
                resource_id=resource_id,
                quantity_change=quantity_change,
                transaction_type=transaction_type,
                reference_id=reference_id,
                actor_id=caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="optimize_resource_allocation",
        description="Compute optimal multi-warehouse to relief-camp supply distribution using OR-Tools LP/MIP solver.",
    )
    async def tool_optimize_resource_allocation(
        disaster_id: str,
        affected_camps: Optional[List[str]] = None,
        available_warehouses: Optional[List[str]] = None,
        available_resources: Optional[List[str]] = None,
        priority_weights: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await optimize_resource_allocation(
                db,
                disaster_id=disaster_id,
                affected_camps=affected_camps,
                available_warehouses=available_warehouses,
                available_resources=available_resources,
                priority_weights=priority_weights,
            )

    @mcp.tool(
        name="optimize_vehicle_assignment",
        description="Assign vehicles to relief delivery tasks respecting vehicle capacity and time windows using OR-Tools VRPTW.",
    )
    async def tool_optimize_vehicle_assignment(
        delivery_requests: Optional[List[Dict[str, Any]]] = None,
        available_vehicles: Optional[List[str]] = None,
        warehouse_locations: Optional[Dict[str, Dict[str, float]]] = None,
        destination_locations: Optional[Dict[str, Dict[str, float]]] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await optimize_vehicle_assignment(
                db,
                delivery_requests=delivery_requests,
                available_vehicles=available_vehicles,
                warehouse_locations=warehouse_locations,
                destination_locations=destination_locations,
            )

    @mcp.tool(
        name="simulate_relief_scenario",
        description="Simulate surge demand or supply constraint scenarios and compare optimization performance metrics.",
    )
    async def tool_simulate_relief_scenario(
        disaster_id: str,
        scenario_parameters: Optional[Dict[str, Any]] = None,
        available_resources: Optional[Dict[str, int]] = None,
        vehicle_capacity: Optional[float] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await simulate_relief_scenario(
                db,
                disaster_id=disaster_id,
                scenario_parameters=scenario_parameters,
                available_resources=available_resources,
                vehicle_capacity=vehicle_capacity,
            )
