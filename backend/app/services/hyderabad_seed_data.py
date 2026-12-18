"""Hyderabad, India Flood Emergency Demo Seed & Live Simulation Scenarios.

All coordinates, entities, weather alerts, inventory levels, and GPS telemetry
created by this module are explicitly marked `is_simulated=True`.
"""

from datetime import datetime, timedelta, timezone
import random
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.database.types import point_wkt
from app.models.disasters import AffectedArea, Disaster, ReliefCamp
from app.models.logistics import Approval, Delivery, DeliveryIncident, OrderItem, ReliefOrder, Route, Vehicle, VehicleLocation
from app.models.supply_chain import Inventory, Product, ResourceRequest, Supplier, Warehouse
from app.models.users_roles import User
from app.services.auth_service import ensure_roles_seeded


async def seed_hyderabad_demo(db: AsyncSession) -> Dict[str, Any]:
    """Idempotently seed the complete Hyderabad flood demonstration scenario."""
    roles = await ensure_roles_seeded(db)

    # 0. Demo RBAC users (passwords hashed via PBKDF2-SHA256)
    demo_users = [
        ("admin@resqgrid.ai", "Aarav Sharma (Admin)", "ResqAdmin!2026", "admin", "NDMA Telangana Command"),
        ("manager@resqgrid.ai", "Priya Reddy (Emergency Manager)", "ResqManager!2026", "emergency_manager", "GHMC Disaster Command"),
        ("operator@resqgrid.ai", "Karthik Rao (Logistics Operator)", "ResqOperator!2026", "logistics_operator", "Telangana Relief Logistics"),
        ("responder@resqgrid.ai", "Vikram Nair (Field Responder)", "ResqField!2026", "field_responder", "NDRF Hyderabad Unit"),
        ("auditor@resqgrid.ai", "Meera Iyer (Compliance Auditor)", "ResqAudit!2026", "auditor", "Relief Audit Cell"),
    ]
    for email, name, pw, role_name, org in demo_users:
        existing_u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if not existing_u:
            db.add(
                User(
                    email=email,
                    full_name=name,
                    password_hash=hash_password(pw),
                    role_id=roles[role_name].id,
                    role_name=role_name,
                    organization=org,
                    is_active=True,
                )
            )
    await db.flush()

    # Check if Hyderabad flood disaster already exists
    existing_dis = (await db.execute(select(Disaster).where(Disaster.id == "dis-hyd-flood-01"))).scalar_one_or_none()
    if existing_dis:
        return {"seeded": False, "reason": "Hyderabad demo already initialized", "disaster_id": existing_dis.id}

    now = datetime.now(timezone.utc)

    # 1. One Flood Emergency (Hyderabad Musi Basin)
    disaster = Disaster(
        id="dis-hyd-flood-01",
        title="Hyderabad Musi Basin Monsoon Flash Flood (SIMULATED)",
        disaster_type="flood",
        severity="critical",
        status="active",
        region="Hyderabad, Telangana, India",
        description=(
            "SIMULATED SCENARIO: Intense convective rainfall across Greater Hyderabad caused Musi river "
            "overflow and severe urban waterlogging across Chaderghat, Malakpet, Amberpet, and LB Nagar corridors."
        ),
        source="simulated_imd_ghmc_telemetry",
        latitude=17.3753,
        longitude=78.4980,
        geom=point_wkt(78.4980, 17.3753),
        affected_population=48500,
        risk_score=87.4,
        is_simulated=True,
        data_freshness=now,
        last_updated=now,
    )
    db.add(disaster)

    # 2. Affected Areas with 1 explicit road blockage at Chaderghat Musi Bridge
    areas_spec = [
        {
            "id": "area-hyd-malakpet",
            "name": "Malakpet & Chaderghat Lowlands",
            "risk_level": "critical",
            "population": 19200,
            "accessible_shelters": 2,
            "lat": 17.3718,
            "lon": 78.4976,
            "water_level_m": 1.85,
            "road_closures": [
                {
                    "closure_id": "blk-hyd-chaderghat-01",
                    "road_name": "Chaderghat Musi River Bridge (NH-65 Link)",
                    "latitude": 17.3736,
                    "longitude": 78.4922,
                    "radius_km": 0.9,
                    "blocked": True,
                    "reason": "SIMULATED: Bridge deck inundated 1.4m; heavy vehicle crossing prohibited.",
                }
            ],
            "polygon": [[
                [78.485, 17.365], [78.510, 17.365], [78.510, 17.381], [78.485, 17.381], [78.485, 17.365]
            ]],
        },
        {
            "id": "area-hyd-amberpet",
            "name": "Amberpet & Golnaka Basin",
            "risk_level": "high",
            "population": 16400,
            "accessible_shelters": 2,
            "lat": 17.3886,
            "lon": 78.5150,
            "water_level_m": 1.25,
            "road_closures": [],
            "polygon": [[
                [78.503, 17.381], [78.528, 17.381], [78.528, 17.398], [78.503, 17.398], [78.503, 17.381]
            ]],
        },
        {
            "id": "area-hyd-lbnagar",
            "name": "LB Nagar & Nagole Floodplain",
            "risk_level": "high",
            "population": 12900,
            "accessible_shelters": 3,
            "lat": 17.3457,
            "lon": 78.5522,
            "water_level_m": 1.05,
            "road_closures": [],
            "polygon": [[
                [78.538, 17.335], [78.568, 17.335], [78.568, 17.359], [78.538, 17.359], [78.538, 17.335]
            ]],
        },
    ]
    for a in areas_spec:
        coords = a["polygon"][0]
        poly_wkt = "SRID=4326;POLYGON((" + ", ".join(f"{p[0]:.5f} {p[1]:.5f}" for p in coords) + "))"
        db.add(
            AffectedArea(
                id=a["id"],
                disaster_id=disaster.id,
                name=a["name"],
                risk_level=a["risk_level"],
                population=a["population"],
                accessible_shelters=a["accessible_shelters"],
                centroid_lat=a["lat"],
                centroid_lon=a["lon"],
                boundary_geom=poly_wkt,
                boundary_geojson={"type": "Polygon", "coordinates": a["polygon"]},
                road_closures=a["road_closures"],
                water_level_m=a["water_level_m"],
                is_simulated=True,
            )
        )

    # 3. Three Affected Relief Camps
    camps_spec = [
        ("camp-hyd-malakpet", "area-hyd-malakpet", "Malakpet Indoor Stadium Relief Camp", "Malakpet Main Rd, Hyderabad", 17.3728, 78.5032, 1800, 1450, 1, "relief_camp"),
        ("camp-hyd-amberpet", "area-hyd-amberpet", "Amberpet Municipal Community Shelter", "Amberpet Circle, Hyderabad", 17.3902, 78.5178, 1500, 1180, 1, "relief_camp"),
        ("camp-hyd-lbnagar", "area-hyd-lbnagar", "LB Nagar Saroornagar Relief & Medical Hub", "LB Nagar Ring Rd, Hyderabad", 17.3489, 78.5511, 2200, 1620, 2, "relief_camp"),
    ]
    for cid, aid, name, addr, lat, lon, cap, occ, prio, ctype in camps_spec:
        db.add(
            ReliefCamp(
                id=cid,
                disaster_id=disaster.id,
                affected_area_id=aid,
                name=name,
                address=addr,
                latitude=lat,
                longitude=lon,
                geom=point_wkt(lon, lat),
                capacity=cap,
                current_occupancy=occ,
                priority_level=prio,
                status="active",
                camp_type=ctype,
                contact_name=f"Camp Lead ({cid[-6:]})",
                contact_phone="+91-40-2400-0100",
                is_simulated=True,
            )
        )

    # 4. Five Regional Suppliers
    suppliers_spec = [
        ("sup-hyd-medchal", "Medchal Aqua & Rations Co-op", "Medchal-Malkajgiri", "NH-44 Industrial Estate, Medchal", 17.6297, 78.4814, 0.94, 3.0, "verified", ["water", "food"]),
        ("sup-hyd-uppal", "Uppal Deccan Relief Logistics Ltd", "Uppal East", "IDA Uppal, Hyderabad", 17.4058, 78.5591, 0.91, 2.5, "verified", ["food", "equipment", "hygiene"]),
        ("sup-hyd-patancheru", "Patancheru Pharma & Medical Supply", "Patancheru West", "IDA Bollaram-Patancheru, Hyderabad", 17.5326, 78.2643, 0.96, 3.5, "verified", ["medicine", "hygiene"]),
        ("sup-hyd-shamshabad", "Shamshabad Aero-Cargo Cold Chain", "Shamshabad South", "RGIA Logistics Park, Shamshabad", 17.2403, 78.4294, 0.89, 2.0, "verified", ["medicine", "water", "equipment"]),
        ("sup-hyd-bowenpally", "Bowenpally Wholesale Grain & Shelter", "Secunderabad North", "Bowenpally Market Yard, Hyderabad", 17.4728, 78.4770, 0.82, 4.0, "pending_review", ["food", "equipment"]),
    ]
    for sid, name, reg, addr, lat, lon, rel, lead, ver, cats in suppliers_spec:
        db.add(
            Supplier(
                id=sid,
                name=name,
                region=reg,
                address=addr,
                latitude=lat,
                longitude=lon,
                geom=point_wkt(lon, lat),
                contact_email=f"ops@{sid}.example.invalid",
                contact_phone="+91-40-2700-8800",
                reliability_score=rel,
                lead_time_hours=lead,
                verification_status=ver,
                operating_status="operational",
                categories=cats,
                is_simulated=True,
            )
        )

    # 5. Three Warehouses
    warehouses_spec = [
        ("wh-hyd-balanagar", "WH-BLN-01", "Balanagar Central Relief Depot", "sup-hyd-medchal", "Hyderabad North-West", "IDA Balanagar, Hyderabad", 17.4699, 78.4422, 65000),
        ("wh-hyd-nacharam", "WH-NCR-02", "Nacharam East Emergency Hub", "sup-hyd-uppal", "Hyderabad East", "IDA Nacharam, Hyderabad", 17.4294, 78.5566, 55000),
        ("wh-hyd-shamshabad", "WH-SHM-03", "Shamshabad South Medical & Air Depot", "sup-hyd-shamshabad", "Hyderabad South", "Shamshabad Logistics Corridor, Hyderabad", 17.2582, 78.4148, 50000),
    ]
    for wid, code, name, sid, reg, addr, lat, lon, cap in warehouses_spec:
        db.add(
            Warehouse(
                id=wid,
                code=code,
                name=name,
                supplier_id=sid,
                region=reg,
                address=addr,
                latitude=lat,
                longitude=lon,
                geom=point_wkt(lon, lat),
                capacity_units=cap,
                operating_status="operational",
                is_simulated=True,
            )
        )

    # 6. Standardized Emergency Products
    products_spec = [
        ("prod-water-20l", "RQ-WAT-20L", "Potable Drinking Water (20L Sealed Jerrycan)", "water", "cans", 20.5, 0.025, 45.0, 0.25, False),
        ("prod-food-kit", "RQ-FOD-KIT", "Ready-to-Eat Family Meal Ration Pack", "food", "packs", 4.5, 0.015, 220.0, 0.5, True),
        ("prod-med-ors", "RQ-MED-ORS", "Emergency Medical, ORS & Water Purification Kit", "medicine", "kits", 2.2, 0.008, 380.0, 0.2, True),
        ("prod-hyg-kit", "RQ-HYG-KIT", "Flood Hygiene & Sanitation Kit", "hygiene", "kits", 3.0, 0.012, 190.0, 0.2, False),
        ("prod-eqp-tarp", "RQ-EQP-TRP", "Waterproof Tarpaulin & Solar Lantern Pack", "equipment", "sets", 6.5, 0.030, 650.0, 0.1, False),
    ]
    for pid, sku, name, cat, unit, wkg, vm3, cost, per_p, perish in products_spec:
        db.add(
            Product(
                id=pid,
                sku=sku,
                name=name,
                category=cat,
                unit=unit,
                weight_kg=wkg,
                volume_m3=vm3,
                unit_cost_inr=cost,
                min_daily_per_person=per_p,
                perishable=perish,
            )
        )

    await db.flush()

    # 7. Inventory across Warehouses and Suppliers (deliberately creating tight medicine/water pressure for realism)
    warehouse_stock = [
        ("wh-hyd-balanagar", "sup-hyd-medchal", "prod-water-20l", 2200, 120, 400, 44.0),
        ("wh-hyd-balanagar", "sup-hyd-medchal", "prod-food-kit", 1850, 90, 350, 215.0),
        ("wh-hyd-balanagar", "sup-hyd-patancheru", "prod-med-ors", 520, 40, 200, 370.0),
        ("wh-hyd-balanagar", "sup-hyd-bowenpally", "prod-eqp-tarp", 420, 20, 120, 640.0),
        ("wh-hyd-nacharam", "sup-hyd-uppal", "prod-water-20l", 1600, 100, 350, 46.0),
        ("wh-hyd-nacharam", "sup-hyd-uppal", "prod-food-kit", 2100, 80, 350, 218.0),
        ("wh-hyd-nacharam", "sup-hyd-uppal", "prod-hyg-kit", 1100, 50, 250, 185.0),
        ("wh-hyd-nacharam", "sup-hyd-uppal", "prod-eqp-tarp", 480, 30, 120, 645.0),
        ("wh-hyd-shamshabad", "sup-hyd-shamshabad", "prod-water-20l", 1400, 60, 300, 47.0),
        ("wh-hyd-shamshabad", "sup-hyd-shamshabad", "prod-med-ors", 960, 80, 250, 365.0),
        ("wh-hyd-shamshabad", "sup-hyd-shamshabad", "prod-hyg-kit", 800, 40, 200, 192.0),
        ("wh-hyd-shamshabad", "sup-hyd-shamshabad", "prod-food-kit", 950, 40, 250, 224.0),
    ]
    for wh_id, sup_id, prod_id, avail, resv, thresh, price in warehouse_stock:
        db.add(
            Inventory(
                warehouse_id=wh_id,
                supplier_id=sup_id,
                product_id=prod_id,
                available_quantity=avail,
                reserved_quantity=resv,
                reorder_threshold=thresh,
                unit_price_inr=price,
                expiry_date=now + timedelta(days=90),
                stock_status="low" if avail <= thresh else "adequate",
                is_simulated=True,
            )
        )

    # Supplier reserve inventory rows
    supplier_stock = [
        ("sup-hyd-medchal", "prod-water-20l", 4500, 42.0),
        ("sup-hyd-medchal", "prod-food-kit", 2800, 210.0),
        ("sup-hyd-uppal", "prod-food-kit", 3200, 212.0),
        ("sup-hyd-uppal", "prod-hyg-kit", 2400, 180.0),
        ("sup-hyd-uppal", "prod-eqp-tarp", 1100, 635.0),
        ("sup-hyd-patancheru", "prod-med-ors", 3100, 355.0),
        ("sup-hyd-patancheru", "prod-hyg-kit", 1900, 188.0),
        ("sup-hyd-shamshabad", "prod-med-ors", 2200, 362.0),
        ("sup-hyd-shamshabad", "prod-water-20l", 2600, 45.0),
        ("sup-hyd-bowenpally", "prod-food-kit", 1900, 205.0),
        ("sup-hyd-bowenpally", "prod-eqp-tarp", 950, 620.0),
    ]
    for sup_id, prod_id, avail, price in supplier_stock:
        db.add(
            Inventory(
                warehouse_id=None,
                supplier_id=sup_id,
                product_id=prod_id,
                available_quantity=avail,
                reserved_quantity=0,
                reorder_threshold=200,
                unit_price_inr=price,
                expiry_date=now + timedelta(days=120),
                stock_status="adequate",
                is_simulated=True,
            )
        )

    # 8. Ten Delivery Vehicles around Hyderabad
    vehicles_spec = [
        ("veh-hyd-01", "TS09-RQ-101", "GARUDA-01", "heavy_truck", 8000.0, 32.0, "wh-hyd-balanagar", "available", 17.4692, 78.4430, 0.0),
        ("veh-hyd-02", "TS09-RQ-102", "GARUDA-02", "heavy_truck", 8000.0, 32.0, "wh-hyd-balanagar", "delayed", 17.3742, 78.4912, 4.0),
        ("veh-hyd-03", "TS09-RQ-103", "KAKATIYA-03", "cargo_van", 3500.0, 16.0, "wh-hyd-nacharam", "available", 17.4290, 78.5560, 0.0),
        ("veh-hyd-04", "TS09-RQ-104", "KAKATIYA-04", "heavy_truck", 7500.0, 30.0, "wh-hyd-nacharam", "in_transit", 17.4012, 78.5415, 34.5),
        ("veh-hyd-05", "TS09-RQ-105", "MEDEVAC-05", "refrigerated_van", 3000.0, 14.0, "wh-hyd-shamshabad", "available", 17.2589, 78.4152, 0.0),
        ("veh-hyd-06", "TS09-RQ-106", "MEDEVAC-06", "ambulance_support", 1800.0, 10.0, "wh-hyd-shamshabad", "available", 17.2602, 78.4165, 0.0),
        ("veh-hyd-07", "TS09-RQ-107", "DECCAN-07", "cargo_van", 3500.0, 16.0, "wh-hyd-balanagar", "available", 17.4675, 78.4455, 0.0),
        ("veh-hyd-08", "TS09-RQ-108", "DECCAN-08", "heavy_truck", 9000.0, 36.0, "wh-hyd-nacharam", "available", 17.4281, 78.5582, 0.0),
        ("veh-hyd-09", "TS09-RQ-109", "MUSI-BOAT-09", "boat_carrier", 2500.0, 12.0, "wh-hyd-balanagar", "available", 17.4410, 78.4710, 0.0),
        ("veh-hyd-10", "TS09-RQ-110", "GOLCONDA-10", "cargo_van", 4000.0, 18.0, "wh-hyd-shamshabad", "available", 17.2615, 78.4210, 0.0),
    ]
    for vid, reg, cs, vtype, cap_kg, cap_m3, wh_id, status, lat, lon, spd in vehicles_spec:
        db.add(
            Vehicle(
                id=vid,
                registration_number=reg,
                callsign=cs,
                vehicle_type=vtype,
                capacity_kg=cap_kg,
                capacity_m3=cap_m3,
                home_warehouse_id=wh_id,
                current_status=status,
                driver_name=f"Driver {cs}",
                driver_contact="+91-90000-00000",
                current_lat=lat,
                current_lon=lon,
                current_speed_kmh=spd,
                is_simulated=True,
                last_updated=now,
            )
        )
        db.add(
            VehicleLocation(
                vehicle_id=vid,
                latitude=lat,
                longitude=lon,
                geom=point_wkt(lon, lat),
                speed_kmh=spd,
                status=status,
                is_simulated=True,
                recorded_at=now,
            )
        )

    # 9. Twenty Resource Requests across the 3 Hyderabad camps
    camp_ids = ["camp-hyd-malakpet", "camp-hyd-amberpet", "camp-hyd-lbnagar"]
    prod_qty_matrix = [
        ("prod-water-20l", [1100, 900, 1200, 400]),
        ("prod-food-kit", [950, 820, 1050, 300]),
        ("prod-med-ors", [480, 410, 560, 220]),
        ("prod-hyg-kit", [420, 360, 490, 180]),
        ("prod-eqp-tarp", [260, 210, 310, 120]),
    ]
    req_counter = 1
    for p_idx, (prod_id, qty_list) in enumerate(prod_qty_matrix):
        for c_idx, camp_id in enumerate(camp_ids):
            prio = "critical" if prod_id in ("prod-water-20l", "prod-med-ors") else "high"
            db.add(
                ResourceRequest(
                    id=f"req-hyd-{req_counter:02d}",
                    disaster_id=disaster.id,
                    camp_id=camp_id,
                    product_id=prod_id,
                    requested_quantity=qty_list[c_idx],
                    fulfilled_quantity=0,
                    priority=prio,
                    status="pending",
                    needed_by=now + timedelta(hours=6 + c_idx * 2),
                    is_simulated=True,
                )
            )
            req_counter += 1
        # Add supplemental 4th surge request per product category -> total 20 resource requests
        db.add(
            ResourceRequest(
                id=f"req-hyd-{req_counter:02d}",
                disaster_id=disaster.id,
                camp_id=camp_ids[p_idx % 3],
                product_id=prod_id,
                requested_quantity=qty_list[3],
                fulfilled_quantity=0,
                priority="high",
                status="pending",
                needed_by=now + timedelta(hours=10),
                is_simulated=True,
            )
        )
        req_counter += 1

    # 10. Pre-seeded Routes, 1 Delayed Delivery (blocked at Chaderghat bridge), and 1 In-Transit Delivery
    rte_blocked = Route(
        id="rte-hyd-blocked-01",
        disaster_id=disaster.id,
        origin_label="Balanagar Central Relief Depot",
        destination_label="Malakpet Indoor Stadium Relief Camp",
        origin_lat=17.4699,
        origin_lon=78.4422,
        dest_lat=17.3728,
        dest_lon=78.5032,
        distance_km=15.8,
        estimated_duration_min=44.0,
        route_geojson={
            "type": "LineString",
            "coordinates": [
                [78.4422, 17.4699],
                [78.4685, 17.4210],
                [78.4922, 17.3736],
                [78.5032, 17.3728],
            ],
        },
        known_hazards=[{"name": "Malakpet & Chaderghat Lowlands", "risk_level": "critical"}],
        road_closures=[{"road_name": "Chaderghat Musi River Bridge", "blocked": True}],
        route_confidence=0.35,
        verification_required=True,
        status="blocked",
        is_alternative=False,
        is_simulated=True,
        data_freshness=now,
    )
    rte_east = Route(
        id="rte-hyd-east-02",
        disaster_id=disaster.id,
        origin_label="Nacharam East Emergency Hub",
        destination_label="Amberpet Municipal Community Shelter",
        origin_lat=17.4294,
        origin_lon=78.5566,
        dest_lat=17.3902,
        dest_lon=78.5178,
        distance_km=7.4,
        estimated_duration_min=22.0,
        route_geojson={
            "type": "LineString",
            "coordinates": [
                [78.5566, 17.4294],
                [78.5415, 17.4012],
                [78.5178, 17.3902],
            ],
        },
        known_hazards=[],
        road_closures=[],
        route_confidence=0.82,
        verification_required=True,
        status="active",
        is_alternative=False,
        is_simulated=True,
        data_freshness=now,
    )
    db.add_all([rte_blocked, rte_east])

    ord_delayed = ReliefOrder(
        id="ord-hyd-demo-01",
        order_number="RQO-HYD-0001",
        disaster_id=disaster.id,
        supplier_id="sup-hyd-medchal",
        warehouse_id="wh-hyd-balanagar",
        destination_camp_id="camp-hyd-malakpet",
        total_cost=26600.0,
        delivery_priority="critical",
        status="dispatched",
        approval_required=True,
        created_by="logistics_coordinator_agent",
        notes="SIMULATED initial dispatch delayed at Chaderghat Musi Bridge closure.",
    )
    ord_active = ReliefOrder(
        id="ord-hyd-demo-02",
        order_number="RQO-HYD-0002",
        disaster_id=disaster.id,
        supplier_id="sup-hyd-uppal",
        warehouse_id="wh-hyd-nacharam",
        destination_camp_id="camp-hyd-amberpet",
        total_cost=35800.0,
        delivery_priority="high",
        status="dispatched",
        approval_required=True,
        created_by="logistics_coordinator_agent",
        notes="SIMULATED active eastern corridor relief shipment.",
    )
    db.add_all([ord_delayed, ord_active])
    await db.flush()

    db.add_all([
        OrderItem(order_id=ord_delayed.id, product_id="prod-water-20l", quantity=400, unit_price=44.0, subtotal=17600.0, reserved_quantity=400),
        OrderItem(order_id=ord_delayed.id, product_id="prod-med-ors", quantity=25, unit_price=360.0, subtotal=9000.0, reserved_quantity=25),
        OrderItem(order_id=ord_active.id, product_id="prod-food-kit", quantity=120, unit_price=218.0, subtotal=26160.0, reserved_quantity=120),
        OrderItem(order_id=ord_active.id, product_id="prod-hyg-kit", quantity=52, unit_price=185.0, subtotal=9640.0, reserved_quantity=52),
    ])

    db.add_all([
        Approval(
            id="apr-hyd-demo-01",
            order_id=ord_delayed.id,
            entity_id=ord_delayed.id,
            requested_by="logistics_coordinator_agent",
            justification="Critical potable water & ORS for Malakpet camp.",
            status="approved",
            reviewed_by="manager@resqgrid.ai",
            decision_notes="Approved for immediate dispatch.",
            reviewed_at=now - timedelta(minutes=50),
        ),
        Approval(
            id="apr-hyd-demo-02",
            order_id=ord_active.id,
            entity_id=ord_active.id,
            requested_by="logistics_coordinator_agent",
            justification="Food & hygiene kits for Amberpet shelter.",
            status="approved",
            reviewed_by="manager@resqgrid.ai",
            decision_notes="Approved via Nacharam corridor.",
            reviewed_at=now - timedelta(minutes=30),
        ),
    ])

    del_delayed = Delivery(
        id="del-hyd-delayed-01",
        tracking_code="TRK-HYD-9001",
        order_id=ord_delayed.id,
        vehicle_id="veh-hyd-02",
        route_id=rte_blocked.id,
        status="delayed",
        eta=now + timedelta(minutes=48),
        delay_minutes=35,
        expected_quantity=425,
        dispatched_at=now - timedelta(minutes=42),
        is_simulated=True,
    )
    del_active = Delivery(
        id="del-hyd-active-02",
        tracking_code="TRK-HYD-9002",
        order_id=ord_active.id,
        vehicle_id="veh-hyd-04",
        route_id=rte_east.id,
        status="in_transit",
        eta=now + timedelta(minutes=16),
        delay_minutes=0,
        expected_quantity=172,
        dispatched_at=now - timedelta(minutes=14),
        is_simulated=True,
    )
    db.add_all([del_delayed, del_active])
    await db.flush()

    db.add(
        DeliveryIncident(
            id="inc-hyd-chaderghat-01",
            delivery_id=del_delayed.id,
            vehicle_id="veh-hyd-02",
            incident_type="road_closure",
            severity="high",
            latitude=17.3736,
            longitude=78.4922,
            description="SIMULATED: Chaderghat Musi River Bridge submerged (1.4m water). Truck GARUDA-02 halted pending detour.",
            recommended_action="Reroute GARUDA-02 via Amberpet-Ramanthapur bypass or Nagole bridge.",
            resolved=False,
        )
    )

    await db.flush()
    return {
        "seeded": True,
        "disaster_id": disaster.id,
        "camps": 3,
        "suppliers": 5,
        "warehouses": 3,
        "vehicles": 10,
        "resource_requests": 20,
        "is_simulated": True,
    }


def step_simulated_gps(lat: float, lon: float, target_lat: float, target_lon: float, step_ratio: float = 0.12) -> tuple[float, float, float]:
    """Advance simulated GPS coordinates toward target with small realistic jitter."""
    new_lat = lat + (target_lat - lat) * step_ratio + random.uniform(-0.0003, 0.0003)
    new_lon = lon + (target_lon - lon) * step_ratio + random.uniform(-0.0003, 0.0003)
    speed = round(random.uniform(26.0, 38.0), 1)
    return round(new_lat, 6), round(new_lon, 6), speed
