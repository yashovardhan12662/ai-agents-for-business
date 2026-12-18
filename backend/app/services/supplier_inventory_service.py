from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import EntityNotFoundError, InsufficientStockError, ValidationError
from app.core.security import mask_sensitive_contact
from app.models.supply_chain import Inventory, InventoryTransaction, Product, Supplier, Warehouse
from app.optimization.geo import haversine_km
from app.services.audit_service import record_audit_log
from app.services.realtime import event_hub


async def find_suppliers(
    db: AsyncSession,
    resource_type: str,
    required_quantity: int,
    location: Dict[str, float],
    maximum_distance_km: float = 100.0,
) -> List[Dict[str, Any]]:
    lat = float(location.get("latitude", 17.3850))
    lon = float(location.get("longitude", 78.4867))

    suppliers = list((await db.execute(select(Supplier))).scalars().all())
    products = list((await db.execute(select(Product))).scalars().all())
    matching_prod_ids = {
        p.id for p in products if resource_type.lower() in p.category.lower() or resource_type.lower() in p.name.lower() or resource_type.lower() == p.id.lower()
    }
    if not matching_prod_ids:
        matching_prod_ids = {p.id for p in products}

    matches: List[Dict[str, Any]] = []
    for sup in suppliers:
        dist = haversine_km(lat, lon, sup.latitude, sup.longitude)
        if dist > maximum_distance_km:
            continue
        inv_rows = list(
            (
                await db.execute(
                    select(Inventory).where(Inventory.supplier_id == sup.id, Inventory.product_id.in_(matching_prod_ids))
                )
            ).scalars().all()
        )
        avail = sum(i.available_quantity for i in inv_rows)
        avg_price = round(sum(i.unit_price_inr for i in inv_rows) / len(inv_rows), 2) if inv_rows else 0.0
        if avail <= 0 and not any(resource_type.lower() in c.lower() for c in (sup.categories or [])):
            continue
        matches.append(
            {
                "supplier_id": sup.id,
                "supplier_name": sup.name,
                "region": sup.region,
                "available_quantity": avail,
                "can_fully_supply": avail >= required_quantity,
                "distance": dist,
                "estimated_price": round(avg_price * max(1, min(required_quantity, avail or required_quantity)), 2),
                "unit_price_inr": avg_price,
                "lead_time_hours": sup.lead_time_hours,
                "reliability_score": sup.reliability_score,
                "verification_status": sup.verification_status,
                "operating_status": sup.operating_status,
                "is_simulated": sup.is_simulated,
            }
        )

    matches.sort(key=lambda m: (0 if m["verification_status"] == "verified" else 1, -int(m["can_fully_supply"]), m["distance"], m["estimated_price"]))

    if matches:
        await event_hub.publish(
            "supplier.matched",
            {"resource_type": resource_type, "matches_count": len(matches), "top_supplier": matches[0]["supplier_name"]},
        )
    return matches


async def compare_suppliers(
    db: AsyncSession,
    supplier_ids: List[str],
    resource_type: str,
    required_quantity: int,
) -> Dict[str, Any]:
    suppliers = list((await db.execute(select(Supplier).where(Supplier.id.in_(supplier_ids)))).scalars().all())
    if not suppliers:
        raise EntityNotFoundError("Suppliers", ",".join(supplier_ids))

    products = list((await db.execute(select(Product))).scalars().all())
    matching_prod_ids = {
        p.id for p in products if resource_type.lower() in p.category.lower() or resource_type.lower() in p.name.lower() or resource_type.lower() == p.id.lower()
    } or {p.id for p in products}

    ranked: List[Dict[str, Any]] = []
    for sup in suppliers:
        inv_rows = list(
            (
                await db.execute(
                    select(Inventory).where(Inventory.supplier_id == sup.id, Inventory.product_id.in_(matching_prod_ids))
                )
            ).scalars().all()
        )
        avail = sum(i.available_quantity for i in inv_rows)
        unit_price = round(sum(i.unit_price_inr for i in inv_rows) / len(inv_rows), 2) if inv_rows else 100.0
        coverage_ratio = min(1.0, avail / max(1, required_quantity))
        price_score = max(0.1, min(1.0, 120.0 / max(20.0, unit_price)))
        time_score = max(0.1, min(1.0, 12.0 / max(1.0, sup.lead_time_hours)))
        verif_bonus = 1.0 if sup.verification_status == "verified" else 0.65
        composite = round((coverage_ratio * 0.35 + sup.reliability_score * 0.25 + price_score * 0.20 + time_score * 0.20) * verif_bonus * 100.0, 2)

        ranked.append(
            {
                "supplier_id": sup.id,
                "supplier_name": sup.name,
                "available_quantity": avail,
                "coverage_percent": round(coverage_ratio * 100.0, 1),
                "unit_price_inr": unit_price,
                "estimated_total_inr": round(unit_price * required_quantity, 2),
                "lead_time_hours": sup.lead_time_hours,
                "reliability_score": sup.reliability_score,
                "verification_status": sup.verification_status,
                "operating_status": sup.operating_status,
                "composite_score": composite,
            }
        )

    ranked.sort(key=lambda r: r["composite_score"], reverse=True)
    best = ranked[0]
    return {
        "resource_type": resource_type,
        "required_quantity": required_quantity,
        "ranked_suppliers": ranked,
        "comparison_metrics": {
            "weights": {"availability": 0.35, "reliability": 0.25, "cost": 0.20, "lead_time": 0.20},
            "highest_score": best["composite_score"],
            "verified_candidates": sum(1 for r in ranked if r["verification_status"] == "verified"),
        },
        "recommendation_reason": (
            f"Recommended '{best['supplier_name']}' (score {best['composite_score']}/100, "
            f"{best['coverage_percent']}% demand coverage, {best['lead_time_hours']}h lead time, "
            f"verification={best['verification_status']})."
        ),
    }


async def get_supplier_details(db: AsyncSession, supplier_id: str, include_sensitive_contact: bool = True) -> Dict[str, Any]:
    sup = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one_or_none()
    if not sup:
        raise EntityNotFoundError("Supplier", supplier_id)

    inv_rows = list((await db.execute(select(Inventory, Product).join(Product, Inventory.product_id == Product.id).where(Inventory.supplier_id == sup.id))).all())
    inventory_list = [
        {
            "inventory_id": inv.id,
            "product_id": prod.id,
            "product_name": prod.name,
            "category": prod.category,
            "available_quantity": inv.available_quantity,
            "reserved_quantity": inv.reserved_quantity,
            "unit": prod.unit,
            "unit_price_inr": inv.unit_price_inr,
            "stock_status": inv.stock_status,
        }
        for inv, prod in inv_rows
    ]
    contact = (
        {"email": sup.contact_email, "phone": sup.contact_phone}
        if include_sensitive_contact
        else {"email": mask_sensitive_contact(sup.contact_email), "phone": mask_sensitive_contact(sup.contact_phone)}
    )
    return {
        "supplier_id": sup.id,
        "supplier_name": sup.name,
        "region": sup.region,
        "address": sup.address,
        "latitude": sup.latitude,
        "longitude": sup.longitude,
        "contact_information": contact,
        "inventory": inventory_list,
        "operating_status": sup.operating_status,
        "verification_status": sup.verification_status,
        "reliability_score": sup.reliability_score,
        "lead_time_hours": sup.lead_time_hours,
        "is_simulated": sup.is_simulated,
    }


async def check_inventory(
    db: AsyncSession,
    supplier_id: Optional[str] = None,
    warehouse_id: Optional[str] = None,
    resource_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    stmt = (
        select(Inventory, Product, Warehouse, Supplier)
        .join(Product, Inventory.product_id == Product.id)
        .outerjoin(Warehouse, Inventory.warehouse_id == Warehouse.id)
        .outerjoin(Supplier, Inventory.supplier_id == Supplier.id)
    )
    if supplier_id:
        stmt = stmt.where(Inventory.supplier_id == supplier_id)
    if warehouse_id:
        stmt = stmt.where(Inventory.warehouse_id == warehouse_id)
    if resource_type:
        stmt = stmt.where(
            (Product.category.ilike(f"%{resource_type}%")) | (Product.name.ilike(f"%{resource_type}%")) | (Product.id == resource_type)
        )

    rows = (await db.execute(stmt)).all()
    return [
        {
            "inventory_id": inv.id,
            "warehouse_id": inv.warehouse_id,
            "warehouse_name": wh.name if wh else None,
            "supplier_id": inv.supplier_id,
            "supplier_name": sup.name if sup else None,
            "product_id": prod.id,
            "item_name": prod.name,
            "category": prod.category,
            "unit": prod.unit,
            "available_quantity": inv.available_quantity,
            "reserved_quantity": inv.reserved_quantity,
            "unit_price_inr": inv.unit_price_inr,
            "expiry_date": inv.expiry_date.isoformat() if inv.expiry_date else None,
            "stock_status": inv.stock_status,
        }
        for inv, prod, wh, sup in rows
    ]


def _compute_stock_status(available: int, reorder_threshold: int) -> str:
    if available <= 0:
        return "depleted"
    if available <= reorder_threshold:
        return "low"
    return "adequate"


async def reserve_inventory(
    db: AsyncSession,
    resource_id: str,
    quantity: int,
    relief_order_id: str,
    supplier_id: Optional[str] = None,
    warehouse_id: Optional[str] = None,
    actor_id: str = "system",
    actor_role: str = "emergency_manager",
    bypass_threshold_check: bool = False,
) -> Dict[str, Any]:
    if quantity <= 0:
        raise ValidationError("Reservation quantity must be greater than zero.")

    settings = get_settings()
    if not bypass_threshold_check and quantity > settings.APPROVAL_RESERVATION_THRESHOLD_UNITS and actor_role not in ("admin", "emergency_manager"):
        raise InsufficientStockError(
            f"Reservation of {quantity} units exceeds autonomous threshold ({settings.APPROVAL_RESERVATION_THRESHOLD_UNITS}). Human manager approval required."
        )

    stmt = select(Inventory).where(Inventory.product_id == resource_id)
    if warehouse_id:
        stmt = stmt.where(Inventory.warehouse_id == warehouse_id)
    if supplier_id:
        stmt = stmt.where(Inventory.supplier_id == supplier_id)
    stmt = stmt.order_by(Inventory.available_quantity.desc())

    if settings.is_postgres:
        stmt = stmt.with_for_update()

    candidates = list((await db.execute(stmt)).scalars().all())
    if not candidates:
        raise EntityNotFoundError("Inventory", f"resource={resource_id}")

    chosen = next((c for c in candidates if c.available_quantity >= quantity), None)
    if chosen is None:
        total_avail = sum(c.available_quantity for c in candidates)
        raise InsufficientStockError(
            f"Insufficient stock for resource '{resource_id}'. Requested {quantity}, max single-depot available is {max(c.available_quantity for c in candidates)} (total {total_avail})."
        )

    # Atomic conditional update prevents concurrent overselling across both PostgreSQL and SQLite
    upd = (
        update(Inventory)
        .where(Inventory.id == chosen.id, Inventory.available_quantity >= quantity)
        .values(
            available_quantity=Inventory.available_quantity - quantity,
            reserved_quantity=Inventory.reserved_quantity + quantity,
            updated_at=datetime.now(timezone.utc),
        )
    )
    res = await db.execute(upd)
    if res.rowcount != 1:
        raise InsufficientStockError("Concurrent inventory modification detected; stock no longer sufficient.")

    await db.refresh(chosen)
    chosen.stock_status = _compute_stock_status(chosen.available_quantity, chosen.reorder_threshold)

    tx = InventoryTransaction(
        inventory_id=chosen.id,
        warehouse_id=chosen.warehouse_id,
        product_id=chosen.product_id,
        quantity_change=-quantity,
        transaction_type="reserve",
        reference_id=relief_order_id,
        performed_by=actor_id,
        notes=f"Reserved {quantity} units for order {relief_order_id}",
    )
    db.add(tx)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="inventory.reserved",
        resource_type="inventory",
        resource_id=chosen.id,
        details={"resource_id": resource_id, "quantity": quantity, "order_id": relief_order_id},
    )
    await event_hub.publish(
        "inventory.updated",
        {
            "inventory_id": chosen.id,
            "warehouse_id": chosen.warehouse_id,
            "product_id": chosen.product_id,
            "available_quantity": chosen.available_quantity,
            "reserved_quantity": chosen.reserved_quantity,
            "stock_status": chosen.stock_status,
        },
    )
    return {
        "reservation_id": tx.id,
        "supplier_id": chosen.supplier_id,
        "warehouse_id": chosen.warehouse_id,
        "resource_id": resource_id,
        "reserved_quantity": quantity,
        "remaining_available": chosen.available_quantity,
        "reservation_status": "reserved",
        "approval_required": False,
    }


async def update_inventory(
    db: AsyncSession,
    warehouse_id: str,
    resource_id: str,
    quantity_change: int,
    transaction_type: str,
    reference_id: str,
    actor_id: str = "system",
    actor_role: str = "logistics_operator",
) -> Dict[str, Any]:
    inv = (
        await db.execute(
            select(Inventory)
            .where(Inventory.warehouse_id == warehouse_id, Inventory.product_id == resource_id)
            .order_by(Inventory.available_quantity.desc())
        )
    ).scalars().first()
    if not inv:
        raise EntityNotFoundError("Inventory", f"warehouse={warehouse_id}, resource={resource_id}")

    prev_qty = inv.available_quantity
    if transaction_type == "dispatch":
        # Dispatch consumes from reserved stock first, then available stock
        consume_from_reserved = min(inv.reserved_quantity, abs(quantity_change))
        remainder = abs(quantity_change) - consume_from_reserved
        if inv.available_quantity < remainder:
            raise InsufficientStockError("Insufficient stock to complete dispatch.")
        inv.reserved_quantity -= consume_from_reserved
        inv.available_quantity -= remainder
    else:
        new_qty = inv.available_quantity + quantity_change
        if new_qty < 0:
            raise InsufficientStockError(f"Update would cause negative inventory ({new_qty}).")
        inv.available_quantity = new_qty

    inv.stock_status = _compute_stock_status(inv.available_quantity, inv.reorder_threshold)
    inv.updated_at = datetime.now(timezone.utc)

    tx = InventoryTransaction(
        inventory_id=inv.id,
        warehouse_id=warehouse_id,
        product_id=resource_id,
        quantity_change=quantity_change,
        transaction_type=transaction_type,
        reference_id=reference_id,
        performed_by=actor_id,
    )
    db.add(tx)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor_id,
        actor_role=actor_role,
        action="inventory.updated",
        resource_type="inventory",
        resource_id=inv.id,
        details={"transaction_type": transaction_type, "quantity_change": quantity_change, "reference_id": reference_id},
    )
    await event_hub.publish(
        "inventory.updated",
        {
            "inventory_id": inv.id,
            "warehouse_id": warehouse_id,
            "product_id": resource_id,
            "available_quantity": inv.available_quantity,
            "reserved_quantity": inv.reserved_quantity,
            "stock_status": inv.stock_status,
        },
    )
    return {
        "warehouse_id": warehouse_id,
        "resource_id": resource_id,
        "previous_quantity": prev_qty,
        "updated_quantity": inv.available_quantity,
        "transaction_id": tx.id,
        "transaction_status": "committed",
    }
