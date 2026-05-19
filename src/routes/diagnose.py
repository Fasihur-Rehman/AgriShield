"""
Task 17 — POST /api/agent/diagnose Route
AgriShield | feature/ahmad-ai branch

Thin FastAPI wrapper around diagnose_pipeline.run_pipeline().
All logic lives in diagnose_pipeline.py.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from diagnose_pipeline import run_pipeline

logger = logging.getLogger(__name__)
router = APIRouter(tags=["diagnose"])


# ─────────────────────────────────────────────────────────────────────────────
# Request / Response Schemas
# ─────────────────────────────────────────────────────────────────────────────

class FarmerLocation(BaseModel):
    latitude: float
    longitude: float


class ImageClassificationResult(BaseModel):
    label: str
    confidence: float
    runner_up: str | None = None
    runner_up_confidence: float | None = None


class DiagnoseRequest(BaseModel):
    image_b64: str | None = None
    voice_transcript: str = ""
    farmer_location: FarmerLocation
    farmer_budget_pkr: float = 0.0
    farmer_id: str | None = None
    farm_id: str | None = None
    image_classification_result: ImageClassificationResult | None = None
    agent_intent: dict | None = None


# ─────────────────────────────────────────────────────────────────────────────
# Master Endpoint
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/api/agent/diagnose", summary="Master AgriShield diagnostic pipeline")
async def agent_diagnose(req: DiagnoseRequest, request: Request) -> dict[str, Any]:
    """
    Master endpoint — runs the complete 7-step agentic pipeline.
    Called by Samad's orchestrator, Haseeb's Flutter app, and the judges.
    Never returns HTTP 500 — always returns a valid JSON response.
    """
    try:
        img_cls = req.image_classification_result.model_dump() if req.image_classification_result else None

        providers = getattr(request.app.state, "providers", [])
        kb_repo = getattr(request.app.state, "kb_repo", None)
        roman_urdu_dict = getattr(request.app.state, "roman_urdu_dict", {})

        response = await run_pipeline(
            request=req.model_dump(),
            providers=providers,
            kb_repo=kb_repo,
            roman_urdu_dict=roman_urdu_dict,
            image_classification_result=img_cls,
        )
        return response

    except Exception as exc:
        logger.exception("Unhandled error in /api/agent/diagnose")
        return {
            "trace_id": "ag-error",
            "status": "FALLBACK",
            "errors": [str(exc)],
            "workplan": None,
            "pipeline_trace": [],
            "diagnosis": None,
            "matched_provider": None,
            "top_candidates": [],
            "booking": {"status": "NOT_BOOKED", "reason": str(exc)},
            "price_breakdown": {"final_price_pkr": 0, "receipt_labels": {}, "status": "NOT_CALCULATED"},
            "state_transition": None,
            "simulation": {"status": "NOT_EXECUTED", "execution_log": []},
            "fallback_action": "ROUTE_TO_REMOTE_AGRONOMIST",
        }
