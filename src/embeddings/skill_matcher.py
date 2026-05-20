"""
src/embeddings/skill_matcher.py
================================
Task 7 — Multilingual Skill Match Embeddings
AgriShield | feature/ahmad-ai branch

Provides cross-lingual semantic similarity between a farmer's crop issue description
(in Roman Urdu, Urdu, or English) and provider skill tags (in English).

Model: paraphrase-multilingual-MiniLM-L12-v2
  - 50+ languages including Urdu (ur)
  - 384-dimensional embeddings
  - ~30ms CPU inference per query
  - ~120MB disk footprint

This module is consumed by:
  - matching_engine.py → match_provider() as skill_match_score
  - main.py            → startup event for pre-computation
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

try:
    import torch
    from sentence_transformers import SentenceTransformer, util
    HAS_TORCH = True
except (ImportError, OSError) as e:
    HAS_TORCH = False
    logger = logging.getLogger(__name__)
    logger.warning(
        f"Failed to import torch or sentence_transformers. "
        f"Using mock/fallback keyword matching mode. Error: {e}"
    )

    class MockTensor:
        def __init__(self, data=None):
            self.shape = (384,)
            self.data = data or []
        def __repr__(self):
            return "tensor([...])"

    class MockTorch:
        Tensor = MockTensor
        @staticmethod
        def zeros(size):
            return MockTensor()

    import sys
    sys.modules['torch'] = MockTorch
    torch = MockTorch

    class SentenceTransformer:
        pass

    class MockUtil:
        @staticmethod
        def cos_sim(a, b):
            class SimResult:
                def item(self):
                    return 0.5
            return SimResult()
    util = MockUtil

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

# Absolute hard cap. Model max is 128 tokens. 80 words ≈ 100 tokens — safe margin.
MAX_INPUT_WORDS = 80

# Path to the roman urdu normalizer dictionary (written by Haseeb, consumed here)
# Resolved relative to the project root (two levels up from this file)
_PROJECT_ROOT = Path(__file__).parent.parent.parent
ROMAN_URDU_DICT_PATH = _PROJECT_ROOT / "data" / "roman_urdu_dict.json"


# ─────────────────────────────────────────────
# Model Loader (Singleton)
# ─────────────────────────────────────────────

_model: Optional[SentenceTransformer] = None


def get_model() -> SentenceTransformer:
    """
    Returns the singleton SentenceTransformer model instance.
    Loads from HuggingFace cache on first call (~2s), instant thereafter.
    Thread-safe for FastAPI's async context via single-process Uvicorn.
    """
    global _model
    if _model is None:
        if HAS_TORCH:
            logger.info(f"Loading sentence-transformer model: {MODEL_NAME}")
            _model = SentenceTransformer(MODEL_NAME)
            logger.info("Model loaded successfully.")
        else:
            logger.info("Mock SentenceTransformer loaded (fallback keyword matching mode).")
            _model = "MOCK_MODEL"
    return _model


# ─────────────────────────────────────────────
# Roman Urdu Normalizer (consumes Haseeb's dict)
# ─────────────────────────────────────────────

@lru_cache(maxsize=1)
def _load_normalizer_dict() -> dict:
    """
    Loads roman_urdu_dict.json once and caches it in memory.
    Expected schema (Haseeb's file):
    {
        "symptom_map": { "peela": "yellow", "patay": "leaf", ... },
        "constraint_map": { "sasta": "low_budget", "jaldi": "urgent", ... }
    }
    """
    if not ROMAN_URDU_DICT_PATH.exists():
        logger.warning(
            f"roman_urdu_dict.json not found at {ROMAN_URDU_DICT_PATH}. "
            "Normalization will be skipped. Contact Haseeb."
        )
        return {"symptom_map": {}, "constraint_map": {}}

    with open(ROMAN_URDU_DICT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    logger.info(
        f"Loaded normalizer dict: "
        f"{len(data.get('symptom_map', {}))} symptom entries, "
        f"{len(data.get('constraint_map', {}))} constraint entries."
    )
    return data


def normalize_farmer_text(raw_text: str) -> tuple[str, float]:
    """
    Normalizes Roman Urdu / mixed-language farmer input to English-dominant text
    suitable for embedding.

    Steps:
        1. Lowercase and split into tokens.
        2. Map each token through symptom_map and constraint_map.
        3. Leave unmapped tokens as-is (may be English already).
        4. Compute normalization confidence = mapped_tokens / total_tokens.
        5. Enforce MAX_INPUT_WORDS cap to stay within 128 token model limit.

    Args:
        raw_text: Raw farmer input string. Example: "paton pe peela powder agaya hai"

    Returns:
        (normalized_text, confidence_score)
        Example: ("leaf on yellow powder appeared is", 0.83)

    Notes:
        - Confidence < 0.75 should trigger clarification dialog (handled upstream).
        - This function does NOT trigger clarification itself — pure transformation only.
    """
    norm_dict = _load_normalizer_dict()
    symptom_map = norm_dict.get("symptom_map", {})
    constraint_map = norm_dict.get("constraint_map", {})
    combined_map = {**symptom_map, **constraint_map}

    tokens = raw_text.lower().strip().split()

    # Enforce word cap before processing
    if len(tokens) > MAX_INPUT_WORDS:
        logger.debug(f"Input truncated from {len(tokens)} to {MAX_INPUT_WORDS} words.")
        tokens = tokens[:MAX_INPUT_WORDS]

    # Empty input guard
    if not tokens:
        return "", 0.0

    mapped_count = 0
    normalized_tokens = []

    for token in tokens:
        # Strip leading/trailing punctuation so "hai," matches "hai",
        # "patay." matches "patay", etc. (real-world voice transcripts often
        # have commas, periods, and question marks attached to words)
        clean_token = re.sub(r"^[^\w]+|[^\w]+$", "", token)

        if clean_token in combined_map:
            mapped_value = combined_map[clean_token]
            # Only append non-empty mapped values (stop-word drop: "ho" -> "")
            if mapped_value:
                normalized_tokens.append(mapped_value)
            mapped_count += 1
        elif clean_token:
            normalized_tokens.append(clean_token)

    normalized_text = " ".join(normalized_tokens)
    confidence = mapped_count / len(tokens)

    logger.debug(
        f"Normalized: '{raw_text[:60]}' -> '{normalized_text[:60]}'"
        f" | confidence={confidence:.2f}"
    )

    return normalized_text, confidence


# ─────────────────────────────────────────────
# Embedding Computation
# ─────────────────────────────────────────────

def encode_text(text: str) -> torch.Tensor:
    """
    Encodes a single text string into a 384-dimensional embedding tensor.
    Used at inference time for the farmer's query.

    Args:
        text: Normalized English/Urdu text string.

    Returns:
        torch.Tensor of shape (384,), normalized to unit length.
    """
    if HAS_TORCH:
        model = get_model()
        embedding = model.encode(text, convert_to_tensor=True, normalize_embeddings=True)
        return embedding
    else:
        # Return mock tensor with tokenized words
        return MockTensor(data=list(set(text.lower().split())))


def encode_provider_skills(skills: list[str]) -> torch.Tensor:
    """
    Encodes a provider's list of skill tags into a single 384-dim embedding.
    Joins skill tags into one string before encoding to produce a holistic
    representation of the provider's full specialization profile.

    Args:
        skills: List of skill strings. Example: ["Wheat Rust", "Cereal Rust Specialization"]

    Returns:
        torch.Tensor of shape (384,), normalized to unit length.

    Design note:
        Joining is preferred over averaging individual embeddings because it preserves
        co-occurrence relationships between skills (e.g., "cotton bollworm" and "pesticide
        application" form a coherent combined concept).
    """
    if not skills:
        logger.warning("Provider has empty skills list. Returning zero embedding.")
        return torch.zeros(384)

    # Enforce word cap on the joined string
    joined = ", ".join(skills)
    words = joined.split()
    if len(words) > MAX_INPUT_WORDS:
        joined = " ".join(words[:MAX_INPUT_WORDS])

    if HAS_TORCH:
        model = get_model()
        embedding = model.encode(joined, convert_to_tensor=True, normalize_embeddings=True)
        return embedding
    else:
        # Lowercase all skill tags and return them inside MockTensor
        skill_words = []
        for s in skills:
            skill_words.extend(s.lower().replace(",", " ").split())
        return MockTensor(data=list(set(skill_words)))


# ─────────────────────────────────────────────
# Cosine Similarity (The Core Score)
# ─────────────────────────────────────────────

def cosine_skill_match(
    farmer_raw_text: str,
    provider_embedding: torch.Tensor,
) -> tuple[float, float, str]:
    """
    Computes the skill_match_score between a farmer's issue description
    and a pre-computed provider embedding.

    This is the function called by match_provider() in matching_engine.py.

    Args:
        farmer_raw_text:     Raw farmer input (Roman Urdu / Urdu / English).
        provider_embedding:  Pre-computed provider embedding tensor from app.state.

    Returns:
        (skill_match_score, text_confidence, normalized_farmer_text)

        skill_match_score:    float in [0, 1]. Used directly as the skill_match
                              component in the 7-factor weighted scoring formula.
        text_confidence:      float in [0, 1]. Upstream uses this to decide
                              whether to trigger clarification dialog.
        normalized_farmer_text: The English-normalized version of the input,
                              logged in the Antigravity trace for transparency.

    Example:
        score, conf, norm = cosine_skill_match(
            "paton pe peela powder agaya hai",
            provider_embedding=app.state.providers[0]["_embedding"]
        )
        # score ≈ 0.87, conf ≈ 0.83, norm = "leaf on yellow powder appeared is"
    """
    normalized_text, confidence = normalize_farmer_text(farmer_raw_text)
    
    if HAS_TORCH:
        farmer_embedding = encode_text(normalized_text)
        # util.cos_sim returns a 1×1 tensor; .item() extracts the float
        score = util.cos_sim(farmer_embedding, provider_embedding).item()

        # Clamp to [0, 1] — cosine can theoretically return slightly negative values
        # for semantically unrelated inputs; negative skill match score would break
        # the weighted formula's intended behavior.
        score = max(0.0, min(1.0, float(score)))
        return score, confidence, normalized_text
    else:
        farmer_words = set(normalized_text.lower().split())
        provider_skills = set(provider_embedding.data)
        
        if not farmer_words or not provider_skills:
            return 0.0, confidence, normalized_text
            
        intersection = farmer_words.intersection(provider_skills)
        if intersection:
            overlap_ratio = len(intersection) / min(len(farmer_words), len(provider_skills))
            score = 0.4 + 0.6 * overlap_ratio
        else:
            score = 0.0
        return score, confidence, normalized_text


# ─────────────────────────────────────────────
# Batch Scorer (called by match_provider)
# ─────────────────────────────────────────────

def batch_skill_scores(
    farmer_raw_text: str,
    providers: list[dict],
) -> tuple[list[float], float, str]:
    """
    Computes skill_match_score for ALL providers in a single pass.
    More efficient than calling cosine_skill_match() in a loop because the
    farmer embedding is computed only once.

    Args:
        farmer_raw_text:  Raw farmer input string.
        providers:        List of provider dicts, each must have "_embedding" key
                          (set during startup pre-computation).

    Returns:
        (scores_list, text_confidence, normalized_farmer_text)
        scores_list[i] corresponds to providers[i].

    Called by:
        matching_engine.match_provider() — iterates scores_list alongside
        other factor scores to build the composite score for each provider.
    """
    normalized_text, confidence = normalize_farmer_text(farmer_raw_text)
    
    if HAS_TORCH:
        farmer_embedding = encode_text(normalized_text)
        scores = []
        for provider in providers:
            emb = provider.get("_embedding")
            if emb is None:
                logger.warning(
                    f"Provider {provider.get('provider_id')} missing _embedding. "
                    "Was precompute_provider_embeddings() called at startup?"
                )
                scores.append(0.0)
                continue

            score = util.cos_sim(farmer_embedding, emb).item()
            score = max(0.0, min(1.0, float(score)))
            scores.append(score)
        return scores, confidence, normalized_text
    else:
        farmer_words = set(normalized_text.lower().split())
        scores = []
        for provider in providers:
            emb = provider.get("_embedding")
            if emb is None or not farmer_words:
                scores.append(0.0)
                continue
            
            provider_skills = set(emb.data)
            intersection = farmer_words.intersection(provider_skills)
            if intersection:
                overlap_ratio = len(intersection) / min(len(farmer_words), len(provider_skills))
                score = 0.4 + 0.6 * overlap_ratio
            else:
                score = 0.0
            scores.append(score)
        return scores, confidence, normalized_text


# ─────────────────────────────────────────────
# Startup Pre-Computation
# ─────────────────────────────────────────────

def precompute_provider_embeddings(providers: list[dict]) -> list[dict]:
    """
    Pre-computes and caches skill embeddings for all providers at server startup.
    Mutates each provider dict in-place by adding "_embedding" key.

    MUST be called in FastAPI's @app.on_event("startup") before any request is served.
    After this call, providers are ready for O(1) embedding lookup at inference time.

    Args:
        providers: List of provider dicts loaded from providers.json.
                   Each must have a "skills" key (list of strings).

    Returns:
        The same list with "_embedding" added to each provider dict.

    Performance:
        50 providers × ~30ms each = ~1.5 seconds total at startup.
        All subsequent match requests: only 1 encode call (the farmer query).

    Example (in main.py):
        @app.on_event("startup")
        async def startup():
            providers = provider_repo.load_all()
            providers = precompute_provider_embeddings(providers)
            app.state.providers = providers
    """
    model = get_model()  # Ensures model is loaded before loop (avoids repeated init logs)

    logger.info(f"Pre-computing skill embeddings for {len(providers)} providers...")
    for i, provider in enumerate(providers):
        skills = provider.get("skills", [])
        provider["_embedding"] = encode_provider_skills(skills)
        logger.debug(
            f"  [{i+1}/{len(providers)}] {provider.get('name', 'Unknown')} "
            f"— {len(skills)} skills encoded."
        )

    logger.info("Provider embedding pre-computation complete.")
    return providers


# ─────────────────────────────────────────────
# Trace Formatter (for Antigravity Agent's Mind)
# ─────────────────────────────────────────────

def format_skill_match_trace(
    farmer_raw_text: str,
    normalized_text: str,
    confidence: float,
    top_provider_name: str,
    top_score: float,
) -> dict:
    """
    Formats the skill match result as a structured Antigravity trace object.
    Output is appended to the pipeline_trace[] array in the /api/agent/diagnose response
    and rendered in Faseeh's "Agent's Mind" drawer.

    Args:
        farmer_raw_text:      Original unprocessed farmer input.
        normalized_text:      English-normalized version after roman_urdu mapping.
        confidence:           Normalization confidence score (0–1).
        top_provider_name:    Name of the highest-scoring provider.
        top_score:            skill_match_score of that provider (0–1).

    Returns:
        dict conforming to the AgriShield trace schema.
    """
    return {
        "agent": "ProviderMatchAgent",
        "module": "SkillMatchEmbeddings",
        "type": "ActionExecution",
        "content": (
            f"Farmer input: '{farmer_raw_text[:80]}'. "
            f"Normalized to: '{normalized_text[:80]}' "
            f"(confidence: {confidence:.0%}). "
            f"Encoded via {MODEL_NAME} → 384-dim vector. "
            f"Best skill match: {top_provider_name} "
            f"(cosine similarity: {top_score:.2f})."
        ),
        "metadata": {
            "model": MODEL_NAME,
            "raw_input": farmer_raw_text,
            "normalized_input": normalized_text,
            "normalization_confidence": round(confidence, 3),
            "top_skill_match_score": round(top_score, 3),
            "top_provider": top_provider_name,
        },
    }
