"""
src/repositories.py
===================
Single data-access layer for AgriShield.

No other module should call json.load() directly.
All data is loaded ONCE at instantiation, validated by Pydantic v2,
and cached in memory. Any validation failure raises RuntimeError at
boot-time — bad data is never silently swallowed at runtime.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Inline Haversine (stdlib only — no external dependencies)
# ---------------------------------------------------------------------------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance in kilometres between two GPS points."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class Location(BaseModel):
    """GPS coordinate pair."""
    latitude: float
    longitude: float


# ---------------------------------------------------------------------------
# Pydantic model: Provider
# ---------------------------------------------------------------------------

class Provider(BaseModel):
    """
    Maps every field in data/providers.json.
    Extra keys present in the JSON (e.g. future additions) are silently ignored
    rather than crashing validation.
    """

    model_config = ConfigDict(extra="ignore")

    provider_id: str
    name: str
    role: str
    provider_type: Literal["commercial", "ngo", "philanthropist", "government"]
    skills: list[str]
    location: Location
    standard_fee: float
    rating: float = Field(ge=0.0, le=5.0)
    rating_count: int = Field(ge=0)
    rating_bayesian: float = Field(ge=0.0, le=5.0)
    reliability_score: float = Field(ge=0.0, le=1.0)
    cancellation_rate: float = Field(ge=0.0, le=1.0)
    capacity: int = Field(ge=1)
    active_workload: int = Field(ge=0)
    response_time_avg_hr: float = Field(ge=0.0)
    specialization_embedding: Optional[list[float]] = None
    city: str
    availability_matrix: list[list[bool]]
    languages: list[str]
    is_ngo_subsidized: bool
    last_booking_location: Optional[Location] = None
    last_booking_end_time: Optional[str] = None

    # Optional extra field that exists in the current JSON
    review_recency_days: Optional[int] = None

    @field_validator("availability_matrix")
    @classmethod
    def validate_matrix(cls, v: Any) -> list[list[bool]]:
        """
        Accept both a nested bool array (the actual JSON format) AND
        a JSON string (fallback for legacy data written as a string).
        Enforces 7 rows × 14 columns.
        """
        if isinstance(v, str):
            v = json.loads(v)
        if not isinstance(v, list) or len(v) != 7:
            raise ValueError("availability_matrix must have exactly 7 rows (Mon–Sun).")
        for row in v:
            if not isinstance(row, list) or len(row) != 14:
                raise ValueError("Each row of availability_matrix must have exactly 14 columns (6 AM–8 PM).")
        return v


# ---------------------------------------------------------------------------
# Pydantic model: Disease
# ---------------------------------------------------------------------------

class Disease(BaseModel):
    """Maps every field in data/knowledge_base.json."""

    model_config = ConfigDict(extra="ignore")

    disease_id: str
    common_name: str
    urdu_name: str
    roman_urdu_markers: list[str] = Field(min_length=3)
    model_class_label: str
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    contagion_rate: float = Field(ge=0.0, le=1.0)
    complexity_tier: Literal["basic", "intermediate", "complex"]
    required_specialization: str
    recommended_treatment: str
    contagion_radius_km: float = Field(ge=0.0)
    trigger_community_alert: bool
    source_crops: list[str]

    @field_validator("trigger_community_alert")
    @classmethod
    def alert_must_match_rate(cls, v: bool, info: Any) -> bool:
        """
        Enforce the rule: trigger_community_alert must be True when
        contagion_rate > 0.60, and False otherwise.
        """
        rate = info.data.get("contagion_rate")
        if rate is not None:
            expected = rate > 0.60
            if v != expected:
                raise ValueError(
                    f"trigger_community_alert should be {expected} "
                    f"for contagion_rate={rate}, but got {v}."
                )
        return v


# ---------------------------------------------------------------------------
# ProviderRepository
# ---------------------------------------------------------------------------

class ProviderRepository:
    """
    Data-access layer for data/providers.json.

    Loads and validates all provider records at instantiation.
    Raises RuntimeError on missing file or any Pydantic validation failure.
    After construction, all queries operate on the in-memory cache.
    """

    def __init__(self, path: Path) -> None:
        """
        Load and validate providers from a JSON file.

        Args:
            path: Absolute or relative path to providers.json.

        Raises:
            RuntimeError: If the file is missing, unreadable, or contains
                          any object that fails Pydantic validation.
        """
        if not path.exists():
            raise RuntimeError(
                f"[ProviderRepository] File not found: {path}\n"
                "Ensure data/providers.json exists before starting the server."
            )

        try:
            raw: list[dict] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"[ProviderRepository] JSON parse error in {path}: {exc}"
            ) from exc

        validated: list[Provider] = []
        for i, record in enumerate(raw):
            try:
                validated.append(Provider.model_validate(record))
            except Exception as exc:
                pid = record.get("provider_id", f"index {i}")
                raise RuntimeError(
                    f"[ProviderRepository] Validation failed for provider '{pid}': {exc}"
                ) from exc

        self._providers: list[Provider] = validated

    # ------------------------------------------------------------------
    # Query methods
    # ------------------------------------------------------------------

    def load_all(self) -> list[Provider]:
        """Return all cached providers (all 50)."""
        return self._providers

    def get_by_id(self, provider_id: str) -> Provider | None:
        """
        Return the provider matching provider_id, or None if not found.

        Args:
            provider_id: The unique provider identifier, e.g. ``"prov-001"``.
        """
        for p in self._providers:
            if p.provider_id == provider_id:
                return p
        return None

    def filter_by_type(self, provider_type: str) -> list[Provider]:
        """
        Return providers whose provider_type matches the given string.

        Args:
            provider_type: One of ``"commercial"``, ``"ngo"``,
                           ``"philanthropist"``, ``"government"``.
        """
        return [p for p in self._providers if p.provider_type == provider_type]

    def filter_by_radius(
        self,
        lat: float,
        lon: float,
        radius_km: float,
    ) -> list[Provider]:
        """
        Return providers within ``radius_km`` kilometres of (lat, lon).

        Uses the Haversine formula for distance calculation.

        Args:
            lat: Farmer latitude in decimal degrees.
            lon: Farmer longitude in decimal degrees.
            radius_km: Search radius in kilometres.
        """
        return [
            p for p in self._providers
            if haversine_km(lat, lon, p.location.latitude, p.location.longitude) <= radius_km
        ]


# ---------------------------------------------------------------------------
# KnowledgeBaseRepository
# ---------------------------------------------------------------------------

class KnowledgeBaseRepository:
    """
    Data-access layer for data/knowledge_base.json.

    Loads and validates all disease records at instantiation.
    Raises RuntimeError on missing file or any Pydantic validation failure.
    After construction, all queries operate on the in-memory cache.
    """

    def __init__(self, path: Path) -> None:
        """
        Load and validate diseases from a JSON file.

        Args:
            path: Absolute or relative path to knowledge_base.json.

        Raises:
            RuntimeError: If the file is missing, unreadable, or contains
                          any object that fails Pydantic validation.
        """
        if not path.exists():
            raise RuntimeError(
                f"[KnowledgeBaseRepository] File not found: {path}\n"
                "Ensure data/knowledge_base.json exists before starting the server."
            )

        try:
            raw: list[dict] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"[KnowledgeBaseRepository] JSON parse error in {path}: {exc}"
            ) from exc

        validated: list[Disease] = []
        for i, record in enumerate(raw):
            try:
                validated.append(Disease.model_validate(record))
            except Exception as exc:
                did = record.get("disease_id", f"index {i}")
                raise RuntimeError(
                    f"[KnowledgeBaseRepository] Validation failed for disease '{did}': {exc}"
                ) from exc

        self._diseases: list[Disease] = validated

    # ------------------------------------------------------------------
    # Query methods
    # ------------------------------------------------------------------

    def load_all(self) -> list[Disease]:
        """Return all cached disease records (all 10)."""
        return self._diseases

    def get_by_id(self, disease_id: str) -> Disease | None:
        """
        Return the disease matching disease_id, or None if not found.

        Args:
            disease_id: The unique disease identifier, e.g. ``"wheat-rust-001"``.
        """
        for d in self._diseases:
            if d.disease_id == disease_id:
                return d
        return None

    def get_by_model_label(self, label: str) -> Disease | None:
        """
        Return the disease whose model_class_label matches the given label.

        This is used by the TFLite vision pipeline to translate a model
        output class string directly into a Disease record.

        Args:
            label: The model output class string, e.g. ``"Wheat___Yellow_Rust"``.
        """
        for d in self._diseases:
            if d.model_class_label == label:
                return d
        return None

    def match_by_symptoms(self, symptom_keywords: list[str]) -> Disease | None:
        """
        Find the best-matching disease for a list of Roman Urdu symptom keywords.

        Each keyword is checked case-insensitively against all ``roman_urdu_markers``
        across every disease. The disease with the highest overlap is returned.
        Returns None if no disease has at least one matching keyword.

        Args:
            symptom_keywords: Tokenised keywords from the NLP pipeline,
                              e.g. ``["peela", "powder", "zang"]``.
        """
        normalised = [kw.lower() for kw in symptom_keywords if kw and len(kw.strip()) > 1]
        best_disease: Disease | None = None
        best_score: int = 0

        for d in self._diseases:
            markers = [m.lower() for m in d.roman_urdu_markers]
            score = sum(
                1
                for kw in normalised
                if any(kw in marker or marker in kw for marker in markers)
            )
            if score > best_score:
                best_score = score
                best_disease = d

        return best_disease if best_score >= 1 else None
