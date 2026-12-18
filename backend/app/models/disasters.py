from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import JSONType, SpatialGeometry
from app.models.users_roles import new_id, utcnow


class Disaster(Base):
    __tablename__ = "disasters"
    __table_args__ = (
        Index("ix_disasters_status_severity", "status", "severity"),
        Index("ix_disasters_type_region", "disaster_type", "region"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dis"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    disaster_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source: Mapped[str] = mapped_column(String(120), default="manual", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)
    affected_population: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    data_freshness: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    affected_areas: Mapped[list["AffectedArea"]] = relationship("AffectedArea", back_populates="disaster", cascade="all, delete-orphan")
    relief_camps: Mapped[list["ReliefCamp"]] = relationship("ReliefCamp", back_populates="disaster")


class AffectedArea(Base):
    __tablename__ = "affected_areas"
    __table_args__ = (Index("ix_affected_areas_disaster_risk", "disaster_id", "risk_level"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("area"))
    disaster_id: Mapped[str] = mapped_column(ForeignKey("disasters.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    population: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accessible_shelters: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    boundary_geom: Mapped[str | None] = mapped_column(SpatialGeometry("POLYGON", 4326), nullable=True)
    boundary_geojson: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    road_closures: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    water_level_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    disaster: Mapped["Disaster"] = relationship("Disaster", back_populates="affected_areas")
    camps: Mapped[list["ReliefCamp"]] = relationship("ReliefCamp", back_populates="affected_area")


class ReliefCamp(Base):
    __tablename__ = "relief_camps"
    __table_args__ = (Index("ix_relief_camps_disaster_priority", "disaster_id", "priority_level"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("camp"))
    disaster_id: Mapped[str] = mapped_column(ForeignKey("disasters.id"), nullable=False, index=True)
    affected_area_id: Mapped[str | None] = mapped_column(ForeignKey("affected_areas.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    current_occupancy: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1 (highest) to 5
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    camp_type: Mapped[str] = mapped_column(String(64), default="relief_camp", nullable=False)  # relief_camp | hospital
    contact_name: Mapped[str] = mapped_column(String(120), default="Camp Coordinator", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    disaster: Mapped["Disaster"] = relationship("Disaster", back_populates="relief_camps")
    affected_area: Mapped["AffectedArea | None"] = relationship("AffectedArea", back_populates="camps")
