"""
src/geo_utils.py
================
Pure geospatial utility functions for AgriShield.

No external dependencies — stdlib math only.
Imported by:
  - matching_engine.py  (distance score calculation)
  - scheduling_matrix.py (travel buffer injection)
  - simulation_engine.py (contagion radius neighbour lookup)

All distances are in kilometres, all times in minutes, all slots are 1-hour units.
"""

from __future__ import annotations

import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two GPS coordinates.

    Uses the Haversine formula which accounts for the Earth's curvature.
    Returns a straight-line (as-the-crow-flies) distance — NOT road distance.
    For road distance, pass the result through ``travel_time_min`` with the
    appropriate ``road_factor``.

    Args:
        lat1: Latitude of point 1 in decimal degrees.
        lon1: Longitude of point 1 in decimal degrees.
        lat2: Latitude of point 2 in decimal degrees.
        lon2: Longitude of point 2 in decimal degrees.

    Returns:
        Distance in kilometres (float).

    Example:
        >>> haversine_km(33.6938, 73.0090, 33.6844, 72.9892)
        2.09...  # G-11 to G-13, Islamabad
    """
    R = 6371.0  # Earth's mean radius in km

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def travel_time_min(
    distance_km: float,
    road_factor: float = 1.3,
    avg_speed_kmh: float = 35.0,
) -> float:
    """
    Estimate road travel time in minutes from a straight-line distance.

    Accounts for Pakistan's rural road conditions via ``road_factor``:
    - 1.3 (default) → rural roads are ~30 % longer than straight-line distance
    - 1.1            → semi-urban / peri-urban roads
    - 1.0            → urban roads (direct routes)

    Formula:
        travel_time = (distance_km * road_factor / avg_speed_kmh) * 60

    Args:
        distance_km: Straight-line distance in km (from ``haversine_km``).
        road_factor: Multiplier to convert crow-flies distance to road distance.
                     Defaults to 1.3 for rural Pakistan.
        avg_speed_kmh: Average vehicle speed in km/h.
                       Defaults to 35 km/h for rural roads.

    Returns:
        Estimated travel time in minutes (float).

    Example:
        >>> travel_time_min(2.09)
        4.64...  # ~4.7 minutes for a 2.1 km trip in rural conditions
    """
    return (distance_km * road_factor / avg_speed_kmh) * 60.0


def travel_buffer_slots(travel_min: float) -> int:
    """
    Convert a travel time in minutes into the number of 1-hour schedule slots to block.

    Each availability-matrix slot represents 1 hour. This function returns how many
    full slots must be reserved as a travel buffer before or after a booking so that
    the provider is not double-booked while still in transit.

    Formula:
        slots = ceil(travel_min / 60)

    Args:
        travel_min: Travel time in minutes (from ``travel_time_min``).

    Returns:
        Number of 1-hour slots to block as a travel buffer (int, minimum 1).

    Examples:
        >>> travel_buffer_slots(30)   # 30 min → 1 slot
        1
        >>> travel_buffer_slots(60)   # exactly 60 min → 1 slot
        1
        >>> travel_buffer_slots(75)   # 75 min → 2 slots
        2
        >>> travel_buffer_slots(4.7)  # short trip → still 1 slot minimum
        1
    """
    return max(1, math.ceil(travel_min / 60.0))
