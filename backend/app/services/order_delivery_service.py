from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ApprovalRequiredError,
    AuthorizationError,
    EntityNotFoundError,
    ValidationError,
)
from app.core.security import sanitize_untrusted_text
from app.models.disasters import ReliefCamp
from app.models.logistics import Approval, Delivery, DeliveryIncident, OrderItem, ReliefOrder, Route, Vehicle
from app.models.supply_chain import Product, Supplier, Warehouse
from app.services.audit_service import record_audit_log, send_notification
from app.services.realtime import event_hub
from app.services.routing_fleet_service import find_safe_routes, recalculate_route
from app.services.supplier_inventory_service import reserve_inventory


async def create_relief_order(
    db: AsyncSession,
    warehouse_id: str,
    destination_camp_id: str,
    items: List[str],
    quantities: List[int],
    delivery_priority: str = "high",
    supplier_id: Optional[str] = None,
    disaster_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    created_by: str = "logistics_coordinator_agent",
    actor_role: str = "logistics_operator",
) -> Dict[str, Any]:
    if not items or len(items) != len(quantities):
        raise ValidationError("items and quantities must be non-empty lists of equal length.")

    if idempotency_key:
        existing = (await db.execute(select(ReliefOrder).where(ReliefOrder.idempotency_key == idempotency_key))).scalar_one_or_none()
        if existing:
            return {
                "order_id": existing.id,
                "order_number": existing.order_number,
                "total_cost": existing.total_cost,
                "order_status": existing.status,
                "approval_required": existing.approval_required,
                "items_count": len(items),
                "idempotent_replay": True,
            }

    wh = (await db.execute(select(Warehouse).where(Warehouse.id == warehouse_id))).scalar_one_or_none()
    if not wh:
        raise EntityNotFoundError("Warehouse", warehouse_id)
    camp = (await db.execute(select(ReliefCamp).where(ReliefCamp.id == destination_camp_id))).scalar_one_or_none()
    if not camp:
        raise EntityNotFoundError("ReliefCamp", destination_camp_id)
    if supplier_id:
        sup = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one_or_none()
        if not sup:
            raise EntityNotFoundError("Supplier", supplier_id)

    total_cost = 0.0
    order = ReliefOrder(
        order_number=f"RQO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        disaster_id=disaster_id or camp.disaster_id,
        supplier_id=supplier_id or wh.supplier_id,
        warehouse_id=wh.id,
        destination_camp_id=camp.id,
        total_cost=0.0,
        delivery_priority=delivery_priority,
        status="proposed",
        approval_required=True,
        idempotency_key=idempotency_key,
        created_by=created_by,
    )
    db.add(order)
    await db.flush()

    for prod_id, qty in zip(items, quantities):
        if qty <= 0:
            raise ValidationError(f"Quantity for product '{prod_id}' must be positive.")
        prod = (await db.execute(select(Product).where(Product.id == prod_id))).scalar_one_or_none()
        if not prod:
            raise EntityNotFoundError("Product", prod_id)
        subtotal = round(prod.unit_cost_inr * qty, 2)
        total_cost += subtotal
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                quantity=qty,
                unit_price=prod.unit_cost_inr,
                subtotal=subtotal,
            )
        )

    order.total_cost = round(total_cost, 2)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=created_by,
        actor_role=actor_role,
        action="order.created",
        resource_type="relief_order",
        resource_id=order.id,
        details={"order_number": order.order_number, "total_cost": order.total_cost, "camp_id": camp.id},
    )
    await event_hub.publish(
        "order.created",
        {
            "order_id": order.id,
            "order_number": order.order_number,
            "destination_camp": camp.name,
            "total_cost": order.total_cost,
            "status": order.status,
            "approval_required": True,
        },
    )
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "total_cost": order.total_cost,
        "order_status": order.status,
        "approval_required": True,
        "items_count": len(items),
    }


async def request_order_approval(
    db: AsyncSession,
    order_id: str,
    requested_by: str,
    justification: str,
    workflow_thread_id: Optional[str] = None,
    action_type: str = "procurement_and_dispatch",
) -> Dict[str, Any]:
    order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == order_id))).scalar_one_or_none()
    if not order:
        raise EntityNotFoundError("ReliefOrder", order_id)

    # Idempotent return if pending approval already exists for this order
    existing = (
        await db.execute(select(Approval).where(Approval.order_id == order_id, Approval.status == "pending"))
    ).scalar_one_or_none()
    if existing:
        return {
            "approval_id": existing.id,
            "order_id": order.id,
            "approval_status": existing.status,
            "workflow_thread_id": existing.workflow_thread_id,
        }

    order.status = "pending_approval"
    approval = Approval(
        entity_type="relief_order",
        entity_id=order.id,
        order_id=order.id,
        workflow_thread_id=workflow_thread_id,
        action_type=action_type,
        requested_by=sanitize_untrusted_text(requested_by, 120),
        justification=sanitize_untrusted_text(justification, 1000),
        status="pending",
    )
    db.add(approval)
    await db.flush()

    await send_notification(
        db,
        recipient="emergency_managers",
        title=f"Approval Required: Relief Order {order.order_number}",
        message=f"Order {order.order_number} (INR {order.total_cost:.2f}) awaits authorized human approval. {approval.justification}",
        severity="high",
        entity_type="approval",
        entity_id=approval.id,
    )
    await record_audit_log(
        db,
        actor_id=requested_by,
        actor_role="agent",
        actor_type="agent",
        action="approval.requested",
        resource_type="approval",
        resource_id=approval.id,
        details={"order_id": order.id, "total_cost": order.total_cost},
    )
    return {
        "approval_id": approval.id,
        "order_id": order.id,
        "approval_status": approval.status,
        "workflow_thread_id": approval.workflow_thread_id,
    }


async def review_approval(
    db: AsyncSession,
    approval_id: str,
    approved: bool,
    reviewer_id: str,
    reviewer_role: str,
    decision_notes: str = "",
) -> Dict[str, Any]:
    if reviewer_role not in ("admin", "emergency_manager"):
        raise AuthorizationError("Only an authorized 'emergency_manager' or 'admin' can approve or reject relief operations.")

    approval = (await db.execute(select(Approval).where(Approval.id == approval_id))).scalar_one_or_none()
    if not approval:
        raise EntityNotFoundError("Approval", approval_id)
    if approval.status != "pending":
        raise ValidationError(f"Approval '{approval_id}' is already '{approval.status}'.")

    now = datetime.now(timezone.utc)
    approval.status = "approved" if approved else "rejected"
    approval.reviewed_by = reviewer_id
    approval.decision_notes = sanitize_untrusted_text(decision_notes, 800)
    approval.reviewed_at = now

    if approval.order_id:
        order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == approval.order_id))).scalar_one_or_none()
        if order:
            order.status = "approved" if approved else "rejected"
            order.updated_at = now

    await db.flush()
    await record_audit_log(
        db,
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        action="approval.approved" if approved else "approval.rejected",
        resource_type="approval",
        resource_id=approval.id,
        details={"order_id": approval.order_id, "notes": approval.decision_notes},
    )
    if approved:
        await event_hub.publish(
            "order.approved",
            {
                "approval_id": approval.id,
                "order_id": approval.order_id,
                "reviewed_by": reviewer_id,
            },
        )
    return {
        "approval_id": approval.id,
        "entity_type": approval.entity_type,
        "entity_id": approval.entity_id,
        "order_id": approval.order_id,
        "workflow_thread_id": approval.workflow_thread_id,
        "action_type": approval.action_type,
        "requested_by": approval.requested_by,
        "justification": approval.justification,
        "approval_status": approval.status,
        "reviewed_by": approval.reviewed_by,
        "decision_notes": approval.decision_notes,
        "requested_at": approval.requested_at.isoformat(),
        "reviewed_at": approval.reviewed_at.isoformat() if approval.reviewed_at else None,
    }


async def execute_approved_order(
    db: AsyncSession,
    order_id: str,
    approval_id: str,
    actor_id: str = "logistics_coordinator_agent",
    actor_role: str = "emergency_manager",
) -> Dict[str, Any]:
    order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == order_id))).scalar_one_or_none()
    if not order:
        raise EntityNotFoundError("ReliefOrder", order_id)

    approval = (await db.execute(select(Approval).where(Approval.id == approval_id))).scalar_one_or_none()
    if not approval or approval.order_id != order.id:
        raise ApprovalRequiredError(f"Valid approval record '{approval_id}' matching order '{order_id}' is required.")
    if approval.status != "approved":
        raise ApprovalRequiredError(
            f"Order '{order_id}' cannot be executed because approval '{approval_id}' status is '{approval.status}', not 'approved'."
        )

    if order.status == "dispatched":
        existing_del = (await db.execute(select(Delivery).where(Delivery.order_id == order.id))).scalar_one_or_none()
        return {
            "order_id": order.id,
            "approval_id": approval.id,
            "execution_status": "already_executed",
            "reservation_status": "reserved",
            "dispatch_status": "dispatched",
            "delivery_id": existing_del.id if existing_del else None,
        }

    items = list((await db.execute(select(OrderItem).where(OrderItem.order_id == order.id))).scalars().all())
    total_qty = 0
    for item in items:
        res = await reserve_inventory(
            db,
            resource_id=item.product_id,
            quantity=item.quantity,
            relief_order_id=order.id,
            warehouse_id=order.warehouse_id,
            actor_id=actor_id,
            actor_role=actor_role,
            bypass_threshold_check=True,  # Human approval verified above
        )
        item.reserved_quantity = res["reserved_quantity"]
        total_qty += item.quantity

    # Plan candidate route & assign an available vehicle
    wh = (await db.execute(select(Warehouse).where(Warehouse.id == order.warehouse_id))).scalar_one()
    camp = (await db.execute(select(ReliefCamp).where(ReliefCamp.id == order.destination_camp_id))).scalar_one()
    routes = await find_safe_routes(
        db,
        origin={"label": wh.name, "latitude": wh.latitude, "longitude": wh.longitude},
        destination={"label": camp.name, "latitude": camp.latitude, "longitude": camp.longitude},
        disaster_id=order.disaster_id,
    )
    route_id = routes[0]["route_id"] if routes else None
    est_mins = float(routes[0]["estimated_duration"]) if routes else 35.0

    veh = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.current_status == "available")
            .order_by(Vehicle.capacity_kg.desc())
        )
    ).scalars().first()

    now = datetime.now(timezone.utc)
    delivery = Delivery(
        tracking_code=f"TRK-{uuid.uuid4().hex[:8].upper()}",
        order_id=order.id,
        vehicle_id=veh.id if veh else None,
        route_id=route_id,
        status="in_transit" if veh else "scheduled",
        eta=now + timedelta(minutes=est_mins),
        expected_quantity=total_qty,
        dispatched_at=now if veh else None,
        is_simulated=True,
    )
    db.add(delivery)
    if veh:
        veh.current_status = "dispatched"
        veh.current_speed_kmh = 34.0
        veh.last_updated = now
    order.status = "dispatched"
    order.updated_at = now
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="order.executed",
        resource_type="relief_order",
        resource_id=order.id,
        details={"approval_id": approval.id, "delivery_id": delivery.id, "vehicle_id": veh.id if veh else None},
    )
    await event_hub.publish(
        "delivery.started",
        {
            "delivery_id": delivery.id,
            "tracking_code": delivery.tracking_code,
            "order_id": order.id,
            "vehicle_id": veh.id if veh else None,
            "eta": delivery.eta.isoformat() if delivery.eta else None,
        },
    )
    return {
        "order_id": order.id,
        "approval_id": approval.id,
        "execution_status": "executed",
        "reservation_status": "reserved",
        "dispatch_status": delivery.status,
        "delivery_id": delivery.id,
    }


async def track_delivery(db: AsyncSession, delivery_id: str) -> Dict[str, Any]:
    delivery = (await db.execute(select(Delivery).where(Delivery.id == delivery_id))).scalar_one_or_none()
    if not delivery:
        raise EntityNotFoundError("Delivery", delivery_id)

    veh = None
    if delivery.vehicle_id:
        veh = (await db.execute(select(Vehicle).where(Vehicle.id == delivery.vehicle_id))).scalar_one_or_none()

    incidents = list((await db.execute(select(DeliveryIncident).where(DeliveryIncident.delivery_id == delivery.id))).scalars().all())
    return {
        "delivery_id": delivery.id,
        "tracking_code": delivery.tracking_code,
        "order_id": delivery.order_id,
        "vehicle_id": delivery.vehicle_id,
        "route_id": delivery.route_id,
        "delivery_status": delivery.status,
        "vehicle_location": {"latitude": veh.current_lat, "longitude": veh.current_lon} if veh else None,
        "estimated_arrival": delivery.eta.isoformat() if delivery.eta else None,
        "delay_information": {
            "delay_minutes": delivery.delay_minutes,
            "incidents": [
                {
                    "incident_id": i.id,
                    "incident_type": i.incident_type,
                    "description": i.description,
                    "resolved": i.resolved,
                }
                for i in incidents
            ],
        },
        "expected_quantity": delivery.expected_quantity,
        "received_quantity": delivery.received_quantity,
        "is_simulated": delivery.is_simulated,
    }


async def report_delivery_incident(
    db: AsyncSession,
    delivery_id: str,
    incident_type: str,
    location: Dict[str, float],
    description: str,
    actor_id: str = "monitoring_agent",
    actor_role: str = "field_responder",
) -> Dict[str, Any]:
    delivery = (await db.execute(select(Delivery).where(Delivery.id == delivery_id))).scalar_one_or_none()
    if not delivery:
        raise EntityNotFoundError("Delivery", delivery_id)

    lat = float(location.get("latitude", 17.3720))
    lon = float(location.get("longitude", 78.4910))
    safe_desc = sanitize_untrusted_text(description, 800)

    rec_action = (
        "Trigger immediate route recalculation avoiding flooded corridor and notify camp coordinator of updated ETA."
        if incident_type in ("road_closure", "flood_surge", "delay")
        else "Dispatch backup vehicle from nearest warehouse and verify cargo integrity."
    )
    inc = DeliveryIncident(
        delivery_id=delivery.id,
        vehicle_id=delivery.vehicle_id,
        incident_type=incident_type,
        severity="high",
        latitude=lat,
        longitude=lon,
        description=safe_desc,
        recommended_action=rec_action,
    )
    db.add(inc)
    delivery.status = "delayed"
    delivery.delay_minutes = max(delivery.delay_minutes, 35)
    if delivery.eta:
        delivery.eta = delivery.eta + timedelta(minutes=35)
    await db.flush()

    # Trigger automated reroute when vehicle and destination order are linked
    order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == delivery.order_id))).scalar_one_or_none()
    if delivery.vehicle_id and order:
        camp = (await db.execute(select(ReliefCamp).where(ReliefCamp.id == order.destination_camp_id))).scalar_one_or_none()
        if camp:
            await recalculate_route(
                db,
                vehicle_id=delivery.vehicle_id,
                current_location={"latitude": lat, "longitude": lon},
                destination={"label": camp.name, "latitude": camp.latitude, "longitude": camp.longitude},
                updated_hazards=[{"type": "road_closure", "blocked": True, "latitude": lat, "longitude": lon, "radius_km": 1.0, "description": safe_desc}],
                reason=f"Delivery incident ({incident_type}): {safe_desc}",
            )

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="delivery.incident_reported",
        resource_type="delivery",
        resource_id=delivery.id,
        details={"incident_id": inc.id, "incident_type": incident_type},
    )
    await event_hub.publish(
        "delivery.delayed",
        {
            "delivery_id": delivery.id,
            "tracking_code": delivery.tracking_code,
            "incident_id": inc.id,
            "incident_type": incident_type,
            "delay_minutes": delivery.delay_minutes,
        },
    )
    return {
        "incident_id": inc.id,
        "delivery_id": delivery.id,
        "incident_type": incident_type,
        "incident_status": "recorded_and_replanning",
        "recommended_action": rec_action,
        "replanning_triggered": True,
    }


async def confirm_delivery(
    db: AsyncSession,
    delivery_id: str,
    received_quantity: int,
    recipient_id: str,
    evidence_reference: str,
    actor_role: str = "field_responder",
) -> Dict[str, Any]:
    if actor_role not in ("admin", "emergency_manager", "field_responder"):
        raise AuthorizationError("Authorized recipient confirmation role required to confirm delivery.")
    if not recipient_id or not evidence_reference:
        raise ValidationError("Authorized recipient_id and evidence_reference are mandatory to confirm delivery.")
    if received_quantity < 0:
        raise ValidationError("received_quantity cannot be negative.")

    delivery = (await db.execute(select(Delivery).where(Delivery.id == delivery_id))).scalar_one_or_none()
    if not delivery:
        raise EntityNotFoundError("Delivery", delivery_id)

    now = datetime.now(timezone.utc)
    delivery.received_quantity = received_quantity
    delivery.recipient_id = sanitize_untrusted_text(recipient_id, 120)
    delivery.evidence_reference = sanitize_untrusted_text(evidence_reference, 200)
    delivery.delivered_at = now
    remaining = max(0, delivery.expected_quantity - received_quantity)
    delivery.status = "delivered" if remaining == 0 else "partially_delivered"

    if delivery.vehicle_id:
        veh = (await db.execute(select(Vehicle).where(Vehicle.id == delivery.vehicle_id))).scalar_one_or_none()
        if veh:
            veh.current_status = "available"
            veh.current_speed_kmh = 0.0
            veh.last_updated = now

    order = (await db.execute(select(ReliefOrder).where(ReliefOrder.id == delivery.order_id))).scalar_one_or_none()
    if order:
        order.status = "completed" if remaining == 0 else "partially_delivered"
        order.updated_at = now

    await db.flush()
    await record_audit_log(
        db,
        actor_id=recipient_id,
        actor_role=actor_role,
        action="delivery.confirmed",
        resource_type="delivery",
        resource_id=delivery.id,
        details={"received_quantity": received_quantity, "evidence_reference": delivery.evidence_reference},
    )
    await event_hub.publish(
        "delivery.completed",
        {
            "delivery_id": delivery.id,
            "tracking_code": delivery.tracking_code,
            "delivered_quantity": received_quantity,
            "remaining_quantity": remaining,
        },
    )
    return {
        "delivery_id": delivery.id,
        "delivery_confirmation": delivery.status,
        "delivered_quantity": received_quantity,
        "remaining_quantity": remaining,
        "recipient_id": delivery.recipient_id,
        "evidence_reference": delivery.evidence_reference,
    }
