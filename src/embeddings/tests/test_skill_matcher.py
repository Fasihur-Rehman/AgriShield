"""
src/embeddings/tests/test_skill_matcher.py
==========================================
Tests for Task 7 — Multilingual Skill Match Embeddings
Branch: feature/ahmad-ai

Run: pytest src/embeddings/tests/test_skill_matcher.py -v

Expected: 21 passed in ~18s (model loads once for the entire session)
"""

import sys
from pathlib import Path

import pytest
import torch

# Ensure project root is on sys.path so 'src.embeddings' resolves
_ROOT = Path(__file__).parent.parent.parent.parent  # …/AgriShield-Orchestrator
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.embeddings.skill_matcher import (
    MAX_INPUT_WORDS,
    batch_skill_scores,
    cosine_skill_match,
    encode_provider_skills,
    encode_text,
    format_skill_match_trace,
    normalize_farmer_text,
    precompute_provider_embeddings,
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
        """Pure English input should pass through unchanged (no tokens mapped)."""
        text, conf = normalize_farmer_text("wheat leaves have yellow rust")
        assert "wheat" in text
        assert "yellow" in text
        # English tokens are not in symptom_map → confidence = 0 is correct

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
        assert "low_budget" in text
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
            "paton pe peela powder agaya hai",  # "yellow powder on leaves appeared"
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
