import math
from typing import Iterable, List, Tuple


EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 3)


def point_to_segment_distance_km(
    plat: float,
    plon: float,
    alat: float,
    alon: float,
    blat: float,
    blon: float,
) -> float:
    """Approximate minimum distance in km between point P and line segment A-B."""
    # Local equirectangular projection around A-B midpoint
    mid_lat = math.radians((alat + blat) / 2.0)
    kx = 111.320 * math.cos(mid_lat)
    ky = 110.574

    px, py = (plon - alon) * kx, (plat - alat) * ky
    bx, by = (blon - alon) * kx, (blat - alat) * ky
    seg_len_sq = bx * bx + by * by
    if seg_len_sq <= 1e-12:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / seg_len_sq))
    proj_x, proj_y = t * bx, t * by
    return round(math.hypot(px - proj_x, py - proj_y), 3)


def polyline_intersects_hazard(
    coords_lon_lat: Iterable[Tuple[float, float]],
    hazard_lat: float,
    hazard_lon: float,
    hazard_radius_km: float,
) -> bool:
    pts: List[Tuple[float, float]] = list(coords_lon_lat)
    if len(pts) < 2:
        return False
    for idx in range(len(pts) - 1):
        lon1, lat1 = pts[idx]
        lon2, lat2 = pts[idx + 1]
        if point_to_segment_distance_km(hazard_lat, hazard_lon, lat1, lon1, lat2, lon2) <= hazard_radius_km:
            return True
    return False
