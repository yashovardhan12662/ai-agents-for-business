from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import JSONType, SpatialGeometry
from app.models.users_roles import new_id, utcnow


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (Index("ix_vehicles_status_type", "current_status", "vehicle_type"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("veh"))
    registration_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    callsign: Mapped[str] = mapped_column(String(64), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(48), nullable=False)  # heavy_truck, cargo_van, refrigerated_van, ambulance_support, boat_carrier
    capacity_kg: Mapped[float] = mapped_column(Float, default=5000.0, nullable=False)
    capacity_m3: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    home_warehouse_id: Mapped[str | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True, index=True)
    current_status: Mapped[str] = mapped_column(String(32), default="available", nullable=False, index=True)
    driver_name: Mapped[str] = mapped_column(String(120), default="Assigned Driver", nullable=False)
    driver_contact: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    current_lat: Mapped[float] = mapped_column(Float, default=17.3850, nullable=False)
    current_lon: Mapped[float] = mapped_column(Float, default=78.4867, nullable=False)
    current_speed_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class VehicleLocation(Base):
    __tablename__ = "vehicle_locations"
    __table_args__ = (Index("ix_veh_loc_vehicle_time", "vehicle_id", "recorded_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("vloc"))
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)
    speed_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    heading_deg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="en_route", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Route(Base):
    __tablename__ = "routes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rte"))
    disaster_id: Mapped[str | None] = mapped_column(ForeignKey("disasters.id"), nullable=True, index=True)
    origin_label: Mapped[str] = mapped_column(String(160), nullable=False)
    destination_label: Mapped[str] = mapped_column(String(160), nullable=False)
    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lon: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lon: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    route_geojson: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    route_geom: Mapped[str | None] = mapped_column(SpatialGeometry("LINESTRING", 4326), nullable=True)
    known_hazards: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    road_closures: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    route_confidence: Mapped[float] = mapped_column(Float, default=0.72, nullable=False)
    verification_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="candidate", nullable=False, index=True)
    is_alternative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    data_freshness: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReliefOrder(Base):
    __tablename__ = "relief_orders"
    __table_args__ = (Index("ix_orders_status_priority", "status", "delivery_priority"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ord"))
    order_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    disaster_id: Mapped[str | None] = mapped_column(ForeignKey("disasters.id"), nullable=True, index=True)
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True, index=True)
    warehouse_id: Mapped[str] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    destination_camp_id: Mapped[str] = mapped_column(ForeignKey("relief_camps.id"), nullable=False, index=True)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    delivery_priority: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="proposed", nullable=False, index=True)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(String(120), default="logistics_coordinator_agent", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    approvals: Mapped[list["Approval"]] = relationship("Approval", back_populates="order")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("oit"))
    order_id: Mapped[str] = mapped_column(ForeignKey("relief_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    order: Mapped["ReliefOrder"] = relationship("ReliefOrder", back_populates="items")
    product: Mapped["Product"] = relationship("Product")


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (Index("ix_approvals_status_req", "status", "requested_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("apr"))
    entity_type: Mapped[str] = mapped_column(String(48), default="relief_order", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("relief_orders.id"), nullable=True, index=True)
    workflow_thread_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(64), default="procurement_and_dispatch", nullable=False)
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)  # pending, approved, rejected
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decision_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped["ReliefOrder | None"] = relationship("ReliefOrder", back_populates="approvals")


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (Index("ix_deliveries_status_eta", "status", "eta"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("del"))
    tracking_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("relief_orders.id"), nullable=False, index=True)
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True, index=True)
    route_id: Mapped[str | None] = mapped_column(ForeignKey("routes.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="scheduled", nullable=False, index=True)
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recipient_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    order: Mapped["ReliefOrder"] = relationship("ReliefOrder")
    vehicle: Mapped["Vehicle | None"] = relationship("Vehicle")
    route: Mapped["Route | None"] = relationship("Route")
    incidents: Mapped[list["DeliveryIncident"]] = relationship("DeliveryIncident", back_populates="delivery")


class DeliveryIncident(Base):
    __tablename__ = "delivery_incidents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inc"))
    delivery_id: Mapped[str] = mapped_column(ForeignKey("deliveries.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True, index=True)
    incident_type: Mapped[str] = mapped_column(String(64), nullable=False)  # road_closure, flood_surge, vehicle_breakdown, delay
    severity: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    delivery: Mapped["Delivery"] = relationship("Delivery", back_populates="incidents")
