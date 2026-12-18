"""Initial RESQGRID AI schema with PostGIS spatial support.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # Import Base metadata to create all 25 tables cleanly across PostgreSQL/PostGIS and SQLite
    from app.database.session import Base
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=bind)

    if is_pg:
        spatial_indexes = [
            ("ix_disasters_geom_gist", "disasters", "geom"),
            ("ix_affected_areas_geom_gist", "affected_areas", "boundary_geom"),
            ("ix_relief_camps_geom_gist", "relief_camps", "geom"),
            ("ix_suppliers_geom_gist", "suppliers", "geom"),
            ("ix_warehouses_geom_gist", "warehouses", "geom"),
            ("ix_vehicle_locations_geom_gist", "vehicle_locations", "geom"),
            ("ix_routes_geom_gist", "routes", "route_geom"),
        ]
        for idx_name, table_name, col_name in spatial_indexes:
            op.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table_name} USING GIST ({col_name})")


def downgrade() -> None:
    bind = op.get_bind()
    from app.database.session import Base
    import app.models  # noqa: F401

    Base.metadata.drop_all(bind=bind)
