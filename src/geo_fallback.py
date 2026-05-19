"""
Task 14 Sub-Task C — Geo Fallback Coordinate System
AgriShield | feature/ahmad-ai branch

Provides cached Pakistan district coordinates as a fallback when:
  1. Farmer GPS is unavailable (bad signal)
  2. External Maps API is down
  3. Coordinates are implausibly far from Pakistan

Used by:
  - match_provider() — if farmer_lat/lon are invalid or missing
  - POST /api/match  — validates incoming coordinates before passing to engine
  - Any endpoint receiving lat/lon from the Flutter app
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from geo_utils import haversine_km

logger = logging.getLogger(__name__)

FALLBACK_COORDS_PATH = Path("data/fallback_coords.json")

# Pakistan geographic bounding box — any coordinates outside = implausible
PAKISTAN_BBOX = {
    "lat_min": 23.0,
    "lat_max": 37.5,
    "lon_min": 60.0,
    "lon_max": 77.5,
}


class GeoFallback:
    """
    Manages Pakistan district coordinate cache and provides fallback resolution.

    Usage:
        fallback = GeoFallback()
        fallback.load()

        # Validate incoming farmer coordinates
        valid_lat, valid_lon = fallback.resolve(farmer_lat, farmer_lon, hint="Multan")

        # Find nearest district to a coordinate
        nearest = fallback.nearest_district(33.68, 72.98)
    """

    def __init__(self):
        self._districts: list[dict] = []
        self._loaded: bool = False

    def load(self) -> None:
        """
        Loads district data from fallback_coords.json.
        Called once at server startup from main.py.
        Safe to call multiple times (idempotent).
        """
        if self._loaded:
            return
        if not FALLBACK_COORDS_PATH.exists():
            logger.error(
                f"fallback_coords.json not found at {FALLBACK_COORDS_PATH}. "
                "Geo fallback will use hardcoded Islamabad default."
            )
            self._districts = [{
                "name": "Islamabad", "province": "ICT",
                "lat": 33.6844, "lon": 72.9892, "is_urban": True
            }]
            self._loaded = True
            return

        with open(FALLBACK_COORDS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._districts = data.get("districts", [])
        self._loaded    = True
        logger.info(
            f"GeoFallback loaded: {len(self._districts)} Pakistan districts cached."
        )

    def is_valid_pakistan_coordinate(self, lat: float, lon: float) -> bool:
        """
        Returns True if the coordinate is within Pakistan's bounding box.
        Rejects obviously wrong values (0,0), out-of-range, or NaN.

        Args:
            lat: Latitude to validate.
            lon: Longitude to validate.

        Returns:
            bool: True if coordinate is plausibly in Pakistan.
        """
        try:
            return (
                PAKISTAN_BBOX["lat_min"] <= lat <= PAKISTAN_BBOX["lat_max"]
                and PAKISTAN_BBOX["lon_min"] <= lon <= PAKISTAN_BBOX["lon_max"]
            )
        except (TypeError, ValueError):
            return False

    def nearest_district(
        self,
        lat: float,
        lon: float,
        province_filter: Optional[str] = None,
    ) -> dict:
        """
        Finds the nearest district centroid to the given coordinate.

        Args:
            lat:              Input latitude.
            lon:              Input longitude.
            province_filter:  If given, only search within this province.

        Returns:
            dict with {name, province, lat, lon, is_urban, distance_km}

        Raises:
            RuntimeError: if load() was not called before this method.
        """
        if not self._loaded:
            raise RuntimeError("GeoFallback.load() must be called at startup.")

        candidates = self._districts
        if province_filter:
            filtered = [d for d in self._districts
                        if d["province"].lower() == province_filter.lower()]
            if filtered:
                candidates = filtered

        if not candidates:
            raise ValueError(f"No districts found for province={province_filter}")

        best = min(
            candidates,
            key=lambda d: haversine_km(lat, lon, d["lat"], d["lon"])
        )
        return {
            **best,
            "distance_km": round(haversine_km(lat, lon, best["lat"], best["lon"]), 2)
        }

    def resolve(
        self,
        lat:  Optional[float],
        lon:  Optional[float],
        hint: Optional[str] = None,
    ) -> tuple[float, float, bool]:
        """
        Resolves a farmer coordinate to a valid Pakistan lat/lon pair.
        Uses the fallback district grid if the input is invalid.

        Args:
            lat:   Incoming latitude (may be None, 0.0, or out of bounds).
            lon:   Incoming longitude (may be None, 0.0, or out of bounds).
            hint:  Optional district name hint from farmer's text input
                   (e.g., if farmer said "main G-13 mein hun").

        Returns:
            (resolved_lat, resolved_lon, is_fallback)
            is_fallback=True means the input was invalid and a cached
            coordinate was used. Caller should log this for the trace.

        Logic:
            1. If lat/lon are valid Pakistan coordinates → return as-is
            2. If hint is given → find that district by name → return its coords
            3. Otherwise → return nearest district to (lat, lon) if partially valid
            4. Ultimate fallback → Islamabad G-13 (demo scenario default)
        """
        if not self._loaded:
            self.load()

        # Case 1: valid coordinate
        if lat is not None and lon is not None:
            if self.is_valid_pakistan_coordinate(lat, lon):
                return lat, lon, False

        # Case 2: hint-based resolution
        if hint:
            hint_lower = hint.lower()
            for district in self._districts:
                if district["name"].lower() in hint_lower:
                    logger.info(
                        f"GeoFallback: hint match '{district['name']}' "
                        f"→ ({district['lat']}, {district['lon']})"
                    )
                    return district["lat"], district["lon"], True

        # Case 3: nearest to partially valid input
        if lat is not None and lon is not None:
            try:
                nearest = self.nearest_district(lat, lon)
                logger.warning(
                    f"GeoFallback: invalid coordinate ({lat}, {lon}) → "
                    f"nearest district '{nearest['name']}' "
                    f"({nearest['distance_km']}km away)"
                )
                return nearest["lat"], nearest["lon"], True
            except Exception:
                pass

        # Case 4: ultimate fallback — Islamabad G-13 (demo scenario)
        default = next(
            (d for d in self._districts if "Islamabad" in d["name"]),
            self._districts[0]
        )
        logger.error(
            f"GeoFallback: no coordinate or hint provided. "
            f"Using ultimate default: {default['name']} "
            f"({default['lat']}, {default['lon']})"
        )
        return default["lat"], default["lon"], True

    def all_districts(self) -> list[dict]:
        """Returns all cached districts. Used by /api/locations endpoint."""
        return self._districts.copy()


# Module-level singleton — import and use directly
geo_fallback = GeoFallback()
