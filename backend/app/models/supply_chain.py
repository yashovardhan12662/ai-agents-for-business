from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import JSONType, SpatialGeometry
from app.models.users_roles import new_id, utcnow


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (Index("ix_suppliers_verification_status", "verification_status", "operating_status"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("sup"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)
    contact_email: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.85, nullable=False)
    lead_time_hours: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    operating_status: Mapped[str] = mapped_column(String(32), default="operational", nullable=False)
    categories: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    warehouses: Mapped[list["Warehouse"]] = relationship("Warehouse", back_populates="supplier")
    inventories: Mapped[list["Inventory"]] = relationship("Inventory", back_populates="supplier")


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("wh"))
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True, index=True)
    region: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)
    capacity_units: Mapped[int] = mapped_column(Integer, default=50000, nullable=False)
    operating_status: Mapped[str] = mapped_column(String(32), default="operational", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    supplier: Mapped["Supplier | None"] = relationship("Supplier", back_populates="warehouses")
    inventories: Mapped[list["Inventory"]] = relationship("Inventory", back_populates="warehouse")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("prod"))
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # water, food, medicine, equipment, hygiene
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    volume_m3: Mapped[float] = mapped_column(Float, default=0.01, nullable=False)
    unit_cost_inr: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    min_daily_per_person: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    perishable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("available_quantity >= 0", name="ck_inventory_available_nonneg"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_nonneg"),
        Index("ix_inventory_wh_prod", "warehouse_id", "product_id"),
        Index("ix_inventory_sup_prod", "supplier_id", "product_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inv"))
    warehouse_id: Mapped[str | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True, index=True)
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    available_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    unit_price_inr: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    expiry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stock_status: Mapped[str] = mapped_column(String(32), default="adequate", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    warehouse: Mapped["Warehouse | None"] = relationship("Warehouse", back_populates="inventories")
    supplier: Mapped["Supplier | None"] = relationship("Supplier", back_populates="inventories")
    product: Mapped["Product"] = relationship("Product")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    __table_args__ = (Index("ix_inv_tx_wh_created", "warehouse_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("invtx"))
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory.id"), nullable=False, index=True)
    warehouse_id: Mapped[str | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    quantity_change: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(48), nullable=False)  # reserve, release, dispatch, restock, adjust
    reference_id: Mapped[str] = mapped_column(String(120), nullable=False)
    performed_by: Mapped[str] = mapped_column(String(120), default="system", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResourceRequest(Base):
    __tablename__ = "resource_requests"
    __table_args__ = (Index("ix_res_req_camp_status", "camp_id", "status"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("req"))
    disaster_id: Mapped[str] = mapped_column(ForeignKey("disasters.id"), nullable=False, index=True)
    camp_id: Mapped[str] = mapped_column(ForeignKey("relief_camps.id"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    fulfilled_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="high", nullable=False, index=True)  # critical, high, medium, low
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    needed_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camp: Mapped["ReliefCamp"] = relationship("ReliefCamp")
    product: Mapped["Product"] = relationship("Product")


class DemandForecast(Base):
    __tablename__ = "demand_forecasts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fcst"))
    disaster_id: Mapped[str | None] = mapped_column(ForeignKey("disasters.id"), nullable=True, index=True)
    area_id: Mapped[str | None] = mapped_column(ForeignKey("affected_areas.id"), nullable=True, index=True)
    camp_id: Mapped[str | None] = mapped_column(ForeignKey("relief_camps.id"), nullable=True, index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    population_estimate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    forecast_payload: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    shortages_payload: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    assumptions: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    limitations: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
