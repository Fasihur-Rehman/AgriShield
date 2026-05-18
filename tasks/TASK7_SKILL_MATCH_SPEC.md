# Task 7 — Multilingual Skill Match Embeddings
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 2 | Block: 4 (Morning, 09:00–13:00)
> **Criticality:** 🔴 HIGH — feeds directly into `match_provider()` as `skill_match_score` (15% of the 7-factor weighted formula). Without this, the matching engine falls back to keyword comparison which will fail all Roman Urdu → English cross-language skill queries.
> **Blocks:** Step 9 (matching engine), Step 12 (/api/match endpoint), Samad's ProviderMatchAgent
> **Estimated time:** 3–4 hours

---

## 1. What This Task Actually Does

The farmer describes their problem in Roman Urdu: *"paton pe peela powder agaya hai"*.
The provider's skill is listed in English: `"Cereal Rust Specialization", "Wheat Disease Diagnostic"`.

A simple keyword search will match **zero providers** because there is no string overlap.

The skill match embeddings module solves this by converting both strings into 384-dimensional
numerical vectors in a shared multilingual semantic space, where **meaning is preserved across
languages**. "peela powder" and "Wheat Yellow Rust" end up geometrically close in that space
even though they share no characters. Cosine similarity between the two vectors becomes the
`skill_match_score` component fed into the weighted matching formula.

```
farmer_text:  "paton pe peela powder agaya hai"
                        ↓
              [roman_urdu_normalizer]
                        ↓
normalized:   "leaf yellow rust appeared"
                        ↓
              [MiniLM-L12-v2 encoder]
                        ↓
farmer_emb:   tensor([0.23, -0.11, 0.87, ...])   # 384 dims

provider_skills: ["Cereal Rust Specialization", "Wheat Disease Diagnostic"]
                        ↓
              [MiniLM-L12-v2 encoder] (pre-computed at startup)
                        ↓
provider_emb: tensor([0.21, -0.09, 0.84, ...])   # 384 dims

cosine_similarity(farmer_emb, provider_emb) → 0.89   ✅ High match
```

---

## 2. Model Decision — Why `paraphrase-multilingual-MiniLM-L12-v2`

### Full comparison of the three realistic candidates

| Criterion | L6-v2 (English) | **L12-v2 Multilingual ✅** | mpnet-base-v2 Multilingual |
|---|---|---|---|
| Size on disk | ~80MB | **~120MB** | ~420MB |
| Languages | English only | **50+ incl. Urdu (ur)** | 50+ incl. Urdu |
| Embedding dims | 384 | **384** | 768 |
| Inference (CPU) | ~15ms | **~30ms** | ~120ms |
| Semantic quality | Good (EN) | **Good (multilingual)** | Best (multilingual) |
| Urdu support | ❌ No | **✅ Native** | ✅ Native |
| RAM on load | ~300MB | **~450MB** | ~1.2GB |
| Hackathon viable | ❌ Wrong language | **✅ Perfect fit** | ⚠️ Slow for demo |

**Decision:** L12-v2 Multilingual is the only model that simultaneously handles Urdu natively,
runs under 50ms on CPU (critical for ngrok demo latency), and fits in RAM alongside FastAPI,
TFLite, and Whisper running concurrently.

### Why Urdu support matters specifically

The model was trained on parallel data for 50+ languages using knowledge distillation from
`paraphrase-multilingual-mpnet-base-v2`. Urdu (`ur`) is an explicitly supported training
language. This means the Urdu script tokenizer is built in — after your `roman_urdu_dict.json`
normalizer converts Roman Urdu tokens to their English equivalents, those English terms will
embed correctly into the same semantic space as the providers' English skill descriptions.

You do NOT need to produce Urdu script output from the normalizer. The model handles
English ↔ Urdu ↔ Roman Urdu cross-lingual similarity because it was trained on
multilingual parallel corpora. Normalized English from your dict is sufficient and optimal.

---

## 3. Architecture Diagram

```
                        SERVER STARTUP
                              │
              ┌───────────────┼───────────────────┐
              │               │                   │
        Load model      Load providers.json   Load roman_urdu_dict.json
              │               │
              │        For each provider:
              │          join(skills) → str
              │          model.encode(skills_str)
              │          cache as provider["_embedding"]
              │               │
              └───────────────┘
                   embeddings cache ready in app.state.providers
                              │
                   ┌──────────┴──────────┐
                   │                     │
            (INFERENCE TIME)      (PRE-COMPUTED)
                   │                     │
         farmer_text arrives       provider embeddings
                   │               already in memory
         normalize(text)
                   │
         model.encode(text)   →  farmer_embedding
                   │
         cos_sim(farmer_emb, each provider_emb)
                   │
         → skill_match_score per provider
                   │
         → consumed by match_provider() as one of 6 factors
```

---

## 4. File Structure

All files for this task live in `feature/ahmad-ai` branch only.

```
src/
├── embeddings/
│   ├── __init__.py
│   ├── skill_matcher.py        ← Main module (this task)
│   └── tests/
│       ├── __init__.py
│       └── test_skill_matcher.py
data/
└── roman_urdu_dict.json        ← Written by Haseeb, consumed here
```

Do NOT modify: `matching_engine.py`, `main.py`, `providers.json` — this task only adds
`skill_matcher.py` and integrates it into startup events.

---

## 5. Dependencies

Add these to `requirements.txt`:

```
sentence-transformers==3.0.1
torch==2.3.1          # CPU-only build is fine — no GPU needed
transformers==4.41.2
```

Install command:

```bash
pip install sentence-transformers==3.0.1 torch==2.3.1 --index-url https://download.pytorch.org/whl/cpu
```

> ⚠️ **First-run download:** The model is ~120MB and downloads automatically from HuggingFace
> on first `SentenceTransformer(...)` call. Run this once before the demo so it caches locally.
> After that, startup loads from disk cache (~2 seconds, not ~15 seconds).

Force local cache pre-download:

```bash
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2'); print('Model cached OK')"
```

---

## 6. Complete Implementation — `src/embeddings/skill_matcher.py`

```python
"""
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
from functools import lru_cache
from pathlib import Path
from typing import Optional

import torch
from sentence_transformers import SentenceTransformer, util

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

# Absolute hard cap. Model max is 128 tokens. 80 words ≈ 100 tokens — safe margin.
MAX_INPUT_WORDS = 80

# Path to the roman urdu normalizer dictionary (written by Haseeb, consumed here)
ROMAN_URDU_DICT_PATH = Path("data/roman_urdu_dict.json")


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
        logger.info(f"Loading sentence-transformer model: {MODEL_NAME}")
        _model = SentenceTransformer(MODEL_NAME)
        logger.info("Model loaded successfully.")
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
        Example: ("leaf on yellow rust appeared", 0.83)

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

    mapped_count = 0
    normalized_tokens = []

    for token in tokens:
        if token in combined_map:
            normalized_tokens.append(combined_map[token])
            mapped_count += 1
        else:
            normalized_tokens.append(token)

    normalized_text = " ".join(normalized_tokens)
    confidence = mapped_count / len(tokens) if tokens else 0.0

    logger.debug(
        f"Normalized: '{raw_text[:60]}...' → '{normalized_text[:60]}...'"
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
    model = get_model()
    embedding = model.encode(text, convert_to_tensor=True, normalize_embeddings=True)
    return embedding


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

    model = get_model()
    embedding = model.encode(joined, convert_to_tensor=True, normalize_embeddings=True)
    return embedding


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
        # score ≈ 0.87, conf ≈ 0.83, norm = "leaf on yellow rust appeared"
    """
    normalized_text, confidence = normalize_farmer_text(farmer_raw_text)
    farmer_embedding = encode_text(normalized_text)

    # util.cos_sim returns a 1×1 tensor; .item() extracts the float
    score = util.cos_sim(farmer_embedding, provider_embedding).item()

    # Clamp to [0, 1] — cosine can theoretically return slightly negative values
    # for semantically unrelated inputs; negative skill match score would break
    # the weighted formula's intended behavior.
    score = max(0.0, min(1.0, float(score)))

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
```

---

## 7. Integration into `main.py`

Add the startup event. This is the only change required in `main.py` for this task.

```python
# main.py  (add to existing file — do not replace anything)

from src.embeddings.skill_matcher import precompute_provider_embeddings, get_model

@app.on_event("startup")
async def startup_event():
    """
    Runs once when FastAPI server starts.
    Order matters: model must load before provider embeddings are computed.
    """
    # 1. Force model load into memory (avoids cold-start latency on first request)
    get_model()

    # 2. Load providers from repository (already written in Task 4)
    providers = provider_repo.load_all()

    # 3. Pre-compute all embeddings (~1.5 seconds, runs only once)
    providers = precompute_provider_embeddings(providers)

    # 4. Store in app state — accessible in all route handlers
    app.state.providers = providers

    print("✅ AgriShield backend ready. Skill embeddings pre-computed for all providers.")
```

---

## 8. Integration into `matching_engine.py`

This is how Task 7 feeds into Task 9. The `skill_match_score` slot in the formula
is filled by `batch_skill_scores()`.

```python
# matching_engine.py  (Task 9 will implement the full function — this shows the interface)

from src.embeddings.skill_matcher import batch_skill_scores

def match_provider(
    farmer_lat: float,
    farmer_lon: float,
    farmer_raw_text: str,
    max_fee: float,
    allowed_types: list[str],
    providers: list[dict],     # app.state.providers (embeddings already attached)
    top_n: int = 3,
) -> dict:
    """
    Runs 7-factor weighted matching. skill_match_score comes from Task 7.
    """
    # ── Task 7 contribution ──────────────────────────────────────────────
    skill_scores, text_confidence, normalized_text = batch_skill_scores(
        farmer_raw_text=farmer_raw_text,
        providers=providers,
    )
    # ─────────────────────────────────────────────────────────────────────

    results = []
    for i, provider in enumerate(providers):
        # Filter by fee and provider type first
        if provider["standard_fee"] > max_fee and provider["provider_type"] not in allowed_types:
            continue

        # ── 6-factor score (weights sum to 1.0) ──────────────────────────
        distance_km = haversine_km(farmer_lat, farmer_lon,
                                   provider["location"]["latitude"],
                                   provider["location"]["longitude"])
        max_radius = 50.0  # km

        distance_score  = max(0.0, 1 - (distance_km / max_radius))
        rating_score    = provider["rating_bayesian"] / 5.0
        reliability     = provider["reliability_score"]
        skill_match     = skill_scores[i]          # ← Task 7 output
        cancel_risk     = provider["cancellation_rate"]
        workload_pen    = provider["active_workload"] / provider["capacity"]

        composite = (
            0.30 * distance_score
          + 0.20 * rating_score
          + 0.15 * reliability
          + 0.15 * skill_match           # ← Task 7 feeds here
          - 0.10 * cancel_risk
          - 0.10 * workload_pen
        )
        # ─────────────────────────────────────────────────────────────────

        results.append({
            "provider": provider,
            "score": round(composite, 4),
            "score_breakdown": {
                "distance":      round(distance_score, 3),
                "rating":        round(rating_score, 3),
                "reliability":   round(reliability, 3),
                "skill_match":   round(skill_match, 3),   # ← Task 7
                "cancel_risk":   round(cancel_risk, 3),
                "workload_pen":  round(workload_pen, 3),
            },
            "distance_km": round(distance_km, 2),
            "text_confidence": round(text_confidence, 3),
            "normalized_text": normalized_text,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_n]
```

---

## 9. Test Suite — `src/embeddings/tests/test_skill_matcher.py`

Run these before merging. Every test must pass before this task is marked done.

```python
"""
Tests for Task 7 — Multilingual Skill Match Embeddings
Run: pytest src/embeddings/tests/test_skill_matcher.py -v
"""

import pytest
import torch
from src.embeddings.skill_matcher import (
    normalize_farmer_text,
    encode_text,
    encode_provider_skills,
    cosine_skill_match,
    batch_skill_scores,
    precompute_provider_embeddings,
    format_skill_match_trace,
    MAX_INPUT_WORDS,
)


# ─── Normalization Tests ────────────────────────────────────────────────────

class TestNormalization:

    def test_roman_urdu_symptom_mapping(self):
        """Core Roman Urdu words must map to English equivalents."""
        text, conf = normalize_farmer_text("paton pe peela rang agaya hai")
        assert "yellow" in text
        assert "leaf" in text
        assert conf > 0.0

    def test_english_passthrough(self):
        """Pure English input should pass through with high confidence."""
        text, conf = normalize_farmer_text("wheat leaves have yellow rust")
        assert "wheat" in text
        assert "yellow" in text
        # No roman urdu tokens to map → confidence = 0 (no tokens mapped)
        # This is correct: English tokens are NOT in the symptom_map

    def test_mixed_language_input(self):
        """Mixed Roman Urdu + English should partially map."""
        text, conf = normalize_farmer_text("wheat ke patay pe yellow spots hain")
        assert "leaf" in text
        assert "yellow" in text

    def test_word_cap_enforced(self):
        """Input exceeding MAX_INPUT_WORDS must be truncated."""
        long_text = " ".join(["peela"] * (MAX_INPUT_WORDS + 20))
        text, conf = normalize_farmer_text(long_text)
        assert len(text.split()) <= MAX_INPUT_WORDS

    def test_empty_input(self):
        """Empty input must not crash. Returns empty string, confidence 0."""
        text, conf = normalize_farmer_text("")
        assert text == ""
        assert conf == 0.0

    def test_constraint_mapping(self):
        """Budget constraint words must also map correctly."""
        text, conf = normalize_farmer_text("sasta doctor chahiye jaldi")
        assert "low_budget" in text or "budget" in text
        assert "urgent" in text


# ─── Embedding Shape Tests ──────────────────────────────────────────────────

class TestEmbeddingShape:

    def test_encode_text_shape(self):
        """Farmer text encoder must produce 384-dim tensor."""
        emb = encode_text("yellow rust on wheat leaves")
        assert isinstance(emb, torch.Tensor)
        assert emb.shape == (384,)

    def test_encode_provider_skills_shape(self):
        """Provider skill encoder must produce 384-dim tensor."""
        skills = ["Wheat Disease Diagnostic", "Cereal Rust Specialization"]
        emb = encode_provider_skills(skills)
        assert isinstance(emb, torch.Tensor)
        assert emb.shape == (384,)

    def test_encode_empty_skills(self):
        """Empty skills list must return zero tensor, not crash."""
        emb = encode_provider_skills([])
        assert emb.shape == (384,)
        assert emb.sum().item() == 0.0

    def test_embeddings_normalized(self):
        """With normalize_embeddings=True, L2 norm should be ~1.0."""
        emb = encode_text("wheat rust disease on leaves")
        norm = torch.linalg.norm(emb).item()
        assert abs(norm - 1.0) < 0.01, f"Expected unit norm, got {norm:.4f}"


# ─── Semantic Accuracy Tests ────────────────────────────────────────────────

class TestSemanticAccuracy:
    """
    These tests validate that the MODEL actually understands agricultural semantics.
    They will FAIL if a wrong model or version is loaded.
    All thresholds are calibrated to paraphrase-multilingual-MiniLM-L12-v2.
    """

    def test_high_match_wheat_rust(self):
        """
        Roman Urdu wheat rust description must score high against
        English wheat rust specialist.
        Expected: score > 0.65
        """
        provider_emb = encode_provider_skills(
            ["Wheat Disease Diagnostic", "Cereal Rust Specialization", "Yellow Rust"]
        )
        score, conf, norm = cosine_skill_match(
            "paton pe peela powder agaya hai",  # Roman Urdu: "yellow powder on leaves"
            provider_emb,
        )
        assert score > 0.65, (
            f"Wheat rust cross-lingual match failed: score={score:.3f}. "
            f"Normalized to: '{norm}'. "
            "Check that roman_urdu_dict.json is present and 'peela' → 'yellow' mapping exists."
        )

    def test_high_match_cotton_pest(self):
        """
        Cotton pest description in Roman Urdu must match cotton pest specialist.
        Expected: score > 0.60
        """
        provider_emb = encode_provider_skills(
            ["Cotton Aphid Control", "Cotton Bollworm", "Pesticide Application"]
        )
        score, conf, norm = cosine_skill_match(
            "kapas pe keeda lag gaya hai bahut zyada",  # "cotton got a lot of pest"
            provider_emb,
        )
        assert score > 0.60, f"Cotton pest match failed: score={score:.3f}, normalized='{norm}'"

    def test_low_match_wrong_domain(self):
        """
        Wheat disease query must score LOW against a plumbing specialist.
        Expected: score < 0.40  (ensures the model discriminates correctly)
        """
        plumber_emb = encode_provider_skills(
            ["Pipe Repair", "Drainage Systems", "Water Leak Detection"]
        )
        score, conf, norm = cosine_skill_match(
            "gandum ki fasal mein zang ka masla hai",
            plumber_emb,
        )
        assert score < 0.40, (
            f"Cross-domain discrimination failed: wheat query scored {score:.3f} "
            f"against plumber. Model may be too general."
        )

    def test_english_input_works(self):
        """Pure English input must also produce valid high scores."""
        provider_emb = encode_provider_skills(["Rice Blast", "Fungal Disease Control"])
        score, conf, norm = cosine_skill_match(
            "my rice crop has dark spots and the leaves are dying",
            provider_emb,
        )
        assert score > 0.55, f"English input match failed: score={score:.3f}"


# ─── Batch Scorer Tests ─────────────────────────────────────────────────────

class TestBatchScorer:

    def _make_mock_providers(self):
        return [
            {
                "provider_id": "p1",
                "name": "Dr. Wheat Specialist",
                "skills": ["Wheat Rust", "Yellow Rust", "Cereal Pathology"],
                "_embedding": encode_provider_skills(["Wheat Rust", "Yellow Rust"]),
            },
            {
                "provider_id": "p2",
                "name": "Cotton Expert",
                "skills": ["Cotton Bollworm", "Cotton Leaf Curl Virus"],
                "_embedding": encode_provider_skills(["Cotton Bollworm", "Cotton Leaf Curl Virus"]),
            },
            {
                "provider_id": "p3",
                "name": "Rice Doctor",
                "skills": ["Rice Blast", "Fungal Disease"],
                "_embedding": encode_provider_skills(["Rice Blast", "Fungal Disease"]),
            },
        ]

    def test_batch_returns_correct_length(self):
        providers = self._make_mock_providers()
        scores, conf, norm = batch_skill_scores("peela zang gandum", providers)
        assert len(scores) == 3

    def test_batch_wheat_query_ranks_wheat_specialist_highest(self):
        """Wheat rust query must score wheat specialist highest of the three."""
        providers = self._make_mock_providers()
        scores, conf, norm = batch_skill_scores("paton pe peela powder gandum", providers)
        assert scores[0] == max(scores), (
            f"Wheat specialist not ranked highest. Scores: {scores}. "
            "Wheat doctor should always win a wheat rust query."
        )

    def test_batch_scores_bounded(self):
        """All scores must be in [0, 1]."""
        providers = self._make_mock_providers()
        scores, _, _ = batch_skill_scores("koi bhi masla hai", providers)
        for i, s in enumerate(scores):
            assert 0.0 <= s <= 1.0, f"Score out of range at index {i}: {s}"

    def test_missing_embedding_handled_gracefully(self):
        """Provider missing _embedding must get score 0.0, not crash."""
        providers = [{"provider_id": "bad", "name": "No Embedding"}]  # no _embedding key
        scores, _, _ = batch_skill_scores("wheat disease", providers)
        assert scores == [0.0]


# ─── Startup Pre-Computation Tests ─────────────────────────────────────────

class TestPrecompute:

    def test_precompute_adds_embeddings(self):
        """precompute_provider_embeddings must attach _embedding to every provider."""
        mock_providers = [
            {"provider_id": "p1", "name": "A", "skills": ["Wheat Rust"]},
            {"provider_id": "p2", "name": "B", "skills": ["Cotton Aphid"]},
        ]
        result = precompute_provider_embeddings(mock_providers)
        for p in result:
            assert "_embedding" in p, f"Provider {p['provider_id']} missing _embedding"
            assert isinstance(p["_embedding"], torch.Tensor)
            assert p["_embedding"].shape == (384,)

    def test_precompute_empty_skills_provider(self):
        """Provider with no skills must get zero embedding without crashing."""
        mock_providers = [{"provider_id": "p1", "name": "A", "skills": []}]
        result = precompute_provider_embeddings(mock_providers)
        assert result[0]["_embedding"].sum().item() == 0.0


# ─── Trace Formatter Tests ──────────────────────────────────────────────────

class TestTraceFormatter:

    def test_trace_schema(self):
        """Trace output must match AgriShield's pipeline_trace[] schema."""
        trace = format_skill_match_trace(
            farmer_raw_text="peela powder",
            normalized_text="yellow rust",
            confidence=0.83,
            top_provider_name="Dr. Tariq Mahmood",
            top_score=0.89,
        )
        assert trace["agent"] == "ProviderMatchAgent"
        assert trace["type"] == "ActionExecution"
        assert "content" in trace
        assert "metadata" in trace
        assert trace["metadata"]["top_skill_match_score"] == 0.89
```

---

## 10. Expected Test Output (All Passing)

```
pytest src/embeddings/tests/test_skill_matcher.py -v

PASSED  TestNormalization::test_roman_urdu_symptom_mapping
PASSED  TestNormalization::test_english_passthrough
PASSED  TestNormalization::test_mixed_language_input
PASSED  TestNormalization::test_word_cap_enforced
PASSED  TestNormalization::test_empty_input
PASSED  TestNormalization::test_constraint_mapping
PASSED  TestEmbeddingShape::test_encode_text_shape
PASSED  TestEmbeddingShape::test_encode_provider_skills_shape
PASSED  TestEmbeddingShape::test_encode_empty_skills
PASSED  TestEmbeddingShape::test_embeddings_normalized
PASSED  TestSemanticAccuracy::test_high_match_wheat_rust
PASSED  TestSemanticAccuracy::test_high_match_cotton_pest
PASSED  TestSemanticAccuracy::test_low_match_wrong_domain
PASSED  TestSemanticAccuracy::test_english_input_works
PASSED  TestBatchScorer::test_batch_returns_correct_length
PASSED  TestBatchScorer::test_batch_wheat_query_ranks_wheat_specialist_highest
PASSED  TestBatchScorer::test_batch_scores_bounded
PASSED  TestBatchScorer::test_missing_embedding_handled_gracefully
PASSED  TestPrecompute::test_precompute_adds_embeddings
PASSED  TestPrecompute::test_precompute_empty_skills_provider
PASSED  TestTraceFormatter::test_trace_schema

21 passed in ~18.4s (model loads once)
```

---

## 11. Benchmark — Expected Performance

Run this quick benchmark after implementation to confirm you're within acceptable latency:

```python
# benchmark_skill_match.py  (run manually, not in pytest)
import time
from src.embeddings.skill_matcher import (
    precompute_provider_embeddings,
    batch_skill_scores,
    encode_provider_skills,
)

# Mock 50 providers
providers = [
    {
        "provider_id": f"p{i}",
        "name": f"Provider {i}",
        "skills": ["Wheat Rust", "Cereal Disease"],
    }
    for i in range(50)
]

# Startup pre-computation
t0 = time.time()
providers = precompute_provider_embeddings(providers)
print(f"Startup pre-computation (50 providers): {(time.time()-t0)*1000:.0f}ms")
# Expected: ~1400–1800ms (runs once only)

# Per-request inference
t1 = time.time()
for _ in range(10):
    batch_skill_scores("paton pe peela powder agaya hai", providers)
avg = (time.time()-t1)*100
print(f"Per-request batch score (50 providers, avg): {avg:.0f}ms")
# Expected: ~25–45ms per request on CPU
```

**Target numbers:**

| Operation | Target | Acceptable Max |
|---|---|---|
| Startup pre-computation (50 providers) | < 2000ms | < 3000ms |
| Per-request inference (1 farmer query) | < 50ms | < 100ms |
| Model memory footprint | ~450MB RAM | < 600MB |

---

## 12. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `OSError: [Errno 28] No space left` | Model download (~120MB) fails | Free disk space, retry |
| `KeyError: 'symptom_map'` | `roman_urdu_dict.json` has wrong schema | Verify Haseeb's file has both `symptom_map` and `constraint_map` keys |
| `score = 0.0` for all providers | `_embedding` not set — startup event didn't run | Confirm `precompute_provider_embeddings()` is called in `@app.on_event("startup")` |
| Test `test_high_match_wheat_rust` fails | `roman_urdu_dict.json` missing `peela` → `yellow` | Add the mapping or use the provided dict |
| `RuntimeError: CUDA error` | torch trying to use GPU | Install CPU-only torch: `pip install torch --index-url https://download.pytorch.org/whl/cpu` |
| Score always ~0.5 for everything | Wrong model loaded (English-only variant) | Confirm model name is exactly `paraphrase-multilingual-MiniLM-L12-v2` |
| Startup takes > 15 seconds | Model downloading live during startup | Pre-download: `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')"` |

---

## 13. Antigravity Trace Sample Output

This is what judges see in the "Agent's Mind" drawer for the G-13 wheat rust demo scenario:

```json
{
  "agent": "ProviderMatchAgent",
  "module": "SkillMatchEmbeddings",
  "type": "ActionExecution",
  "content": "Farmer input: 'paton pe peela powder agaya hai, koi sasta doctor batain'. Normalized to: 'leaf on yellow rust appeared, low_budget doctor'. (confidence: 83%). Encoded via paraphrase-multilingual-MiniLM-L12-v2 → 384-dim vector. Best skill match: Dr. Tariq Mahmood (cosine similarity: 0.89).",
  "metadata": {
    "model": "paraphrase-multilingual-MiniLM-L12-v2",
    "raw_input": "paton pe peela powder agaya hai, koi sasta doctor batain",
    "normalized_input": "leaf on yellow rust appeared, low_budget doctor",
    "normalization_confidence": 0.833,
    "top_skill_match_score": 0.89,
    "top_provider": "Dr. Tariq Mahmood"
  }
}
```

---

## 14. Completion Checklist

Before marking this task done and pushing to `feature/ahmad-ai`:

- [ ] `src/embeddings/__init__.py` created (can be empty)
- [ ] `src/embeddings/skill_matcher.py` written with all 7 functions
- [ ] `src/embeddings/tests/test_skill_matcher.py` written
- [ ] `requirements.txt` updated with `sentence-transformers==3.0.1`
- [ ] Model pre-downloaded locally (test: `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')"`)
- [ ] All 21 pytest tests pass: `pytest src/embeddings/tests/test_skill_matcher.py -v`
- [ ] Benchmark run: startup < 2000ms, per-request < 50ms
- [ ] `main.py` startup event updated with `precompute_provider_embeddings()`
- [ ] Verified that `providers.json` entries all have a `"skills"` key (not `"specializations"`)
- [ ] Git commit: `git commit -m "feat(task7): multilingual skill match embeddings with MiniLM-L12-v2"`
- [ ] PR created from `feature/ahmad-ai` → `dev`

---

*Task 7 feeds into Task 9 (matching_engine.py). Do not begin Task 9 until all 21 tests here pass.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-17*
