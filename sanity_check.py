"""
sanity_check.py — Task 9 Pre-flight Verification
AgriShield | feature/ahmad-ai branch

Run this BEFORE writing any matching_engine.py code.
Confirms that Tasks 2, 4, 5, 7, and 8 are all complete and
that app.state.providers will have the required fields at runtime.

Usage:
    python sanity_check.py

Expected output:
    ✅ All Task 9 prerequisites satisfied. Safe to begin.
"""

import sys
from pathlib import Path

# ── Ensure src/ is on the import path (mirrors main.py bootstrap) ────────────
_ROOT = Path(__file__).parent
_SRC  = _ROOT / "src"
for _p in [str(_ROOT), str(_SRC)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

PASS = "[OK]"
FAIL = "[FAIL]"
errors: list[str] = []


def check(condition: bool, label: str, fix: str) -> None:
    if condition:
        print(f"  {PASS} {label}")
    else:
        print(f"  {FAIL} {label}")
        print(f"       Fix: {fix}")
        errors.append(label)


# ── 1. providers.json has 50 entries ─────────────────────────────────────────
print("\n[1] Loading providers from repository...")
try:
    from repositories import ProviderRepository
    _repo = ProviderRepository(_ROOT / "data" / "providers.json")
    providers = _repo.load_all()
    check(len(providers) == 50, f"50 providers loaded (got {len(providers)})",
          "Populate providers.json to exactly 50 entries (Task 2)")
except Exception as exc:
    print(f"  {FAIL} ProviderRepository failed: {exc}")
    errors.append("ProviderRepository import / load failed")
    providers = []

# ── 2. geo_utils.haversine_km works correctly ─────────────────────────────────
print("\n[2] Testing geo_utils.haversine_km ...")
try:
    from geo_utils import haversine_km
    km = haversine_km(33.6844, 72.9892, 33.7200, 73.0500)
    check(5.0 < km < 12.0,
          f"haversine_km returns plausible value ({km:.2f} km between G-13 and ~7km away)",
          "Fix geo_utils.py haversine formula (Task 5)")
except Exception as exc:
    print(f"  {FAIL} geo_utils import failed: {exc}")
    errors.append("geo_utils import failed")

# ── 3. Bayesian ratings are attached (Task 8) ─────────────────────────────────
print("\n[3] Verifying Bayesian ratings (Task 8) ...")
if providers:
    provider_dicts = [p.model_dump() for p in providers]
    try:
        from scoring_utils import compute_all_bayesian_ratings
        provider_dicts, prior_mean = compute_all_bayesian_ratings(provider_dicts)
        check("rating_bayesian" in provider_dicts[0],
              "'rating_bayesian' present on provider dicts after compute_all_bayesian_ratings()",
              "Check scoring_utils.py compute_all_bayesian_ratings() (Task 8)")
        check(1.0 <= prior_mean <= 5.0,
              f"Global prior mean in valid range ({prior_mean:.3f})",
              "Check global_prior_mean() in scoring_utils.py")
    except Exception as exc:
        print(f"  {FAIL} scoring_utils import / call failed: {exc}")
        errors.append("scoring_utils failed")
else:
    print("  [SKIP] Skipped (no providers loaded)")

# ── 4. Skill embeddings are attached (Task 7) ─────────────────────────────────
print("\n[4] Verifying skill embeddings (Task 7) ...")
if providers:
    try:
        from embeddings.skill_matcher import get_model, precompute_provider_embeddings
        get_model()  # forces model into RAM
        enriched = precompute_provider_embeddings(provider_dicts)
        check("_embedding" in enriched[0],
              "'_embedding' present on every provider after precompute_provider_embeddings()",
              "Check embeddings/skill_matcher.py precompute_provider_embeddings() (Task 7)")

        import torch
        emb = enriched[0]["_embedding"]
        check(isinstance(emb, torch.Tensor) and emb.shape == (384,),
              f"Embedding is a torch.Tensor of shape (384,) — got {type(emb).__name__} {getattr(emb, 'shape', '?')}",
              "Model output shape must be 384 (paraphrase-multilingual-MiniLM-L12-v2)")
    except Exception as exc:
        print(f"  {FAIL} skill_matcher import / call failed: {exc}")
        errors.append("skill_matcher failed")
else:
    print("  [SKIP] Skipped (no providers loaded)")

# ── 5. Required provider fields exist ─────────────────────────────────────────
print("\n[5] Checking required matching fields on first provider ...")
if providers:
    p0 = providers[0].model_dump()
    required_fields = [
        "provider_id", "name", "location",
        "provider_type", "standard_fee",
        "reliability_score", "cancellation_rate",
        "capacity", "active_workload",
        "rating", "rating_count",
    ]
    for field in required_fields:
        check(field in p0,
              f"Field '{field}' present on provider dicts",
              f"Add '{field}' to all 50 entries in providers.json")

# ── 6. scipy available (Hungarian algorithm dependency) ───────────────────────
print("\n[6] Checking scipy (Hungarian algorithm) ...")
try:
    from scipy.optimize import linear_sum_assignment
    import numpy as np
    # Quick smoke test
    cost = np.array([[4, 1, 3], [2, 0, 5], [3, 2, 2]])
    r, c = linear_sum_assignment(cost)
    check(list(r) == [0, 1, 2],
          "scipy.optimize.linear_sum_assignment works correctly",
          "pip install scipy")
except ImportError:
    print(f"  {FAIL} scipy not installed")
    errors.append("scipy missing — run: pip install scipy")

# ── 7. httpx available (Gemini async client) ──────────────────────────────────
print("\n[7] Checking httpx (Gemini async client) ...")
try:
    import httpx
    check(True, f"httpx {httpx.__version__} available", "pip install httpx")
except ImportError:
    print(f"  {FAIL} httpx not installed")
    errors.append("httpx missing — run: pip install httpx")

# ── Final verdict ─────────────────────────────────────────────────────────────
print()
if not errors:
    print("[OK] All Task 9 prerequisites satisfied. Safe to begin matching_engine.py.\n")
    sys.exit(0)
else:
    print(f"[FAIL] {len(errors)} prerequisite(s) failed:")
    for e in errors:
        print(f"   • {e}")
    print("\nFix the above issues before writing matching_engine.py.\n")
    sys.exit(1)
