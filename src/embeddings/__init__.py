# src/embeddings/__init__.py
# Task 7 — Multilingual Skill Match Embeddings
# Branch: feature/ahmad-ai
#
# Public API for this package:
from .skill_matcher import (
    get_model,
    normalize_farmer_text,
    encode_text,
    encode_provider_skills,
    cosine_skill_match,
    batch_skill_scores,
    precompute_provider_embeddings,
    format_skill_match_trace,
)

__all__ = [
    "get_model",
    "normalize_farmer_text",
    "encode_text",
    "encode_provider_skills",
    "cosine_skill_match",
    "batch_skill_scores",
    "precompute_provider_embeddings",
    "format_skill_match_trace",
]
