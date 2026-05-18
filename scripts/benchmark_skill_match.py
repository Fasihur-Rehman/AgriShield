"""
benchmark_skill_match.py
========================
Task 7 — Performance Benchmark (run manually, NOT in pytest)
Branch: feature/ahmad-ai

Usage:
    python benchmark_skill_match.py

Target numbers:
    Startup pre-computation (50 providers) : < 2000ms  (acceptable max: 3000ms)
    Per-request inference (1 farmer query) : < 50ms    (acceptable max: 100ms)
    Model RAM footprint                    : ~450MB
"""

import sys
import time
from pathlib import Path

# Ensure project root is importable
_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.embeddings.skill_matcher import batch_skill_scores, precompute_provider_embeddings

# ── Build 50 mock providers ─────────────────────────────────────────────────
MOCK_SKILL_SETS = [
    ["Wheat Rust", "Cereal Disease"],
    ["Cotton Bollworm", "Cotton Leaf Curl Virus"],
    ["Rice Blast", "Fungal Disease Control"],
    ["Vegetable Pathology", "Tomato Blight"],
    ["Organic Crop Advisory", "Mango Malformation"],
]

providers = [
    {
        "provider_id": f"p{i}",
        "name": f"Provider {i}",
        "skills": MOCK_SKILL_SETS[i % len(MOCK_SKILL_SETS)],
    }
    for i in range(50)
]

# ── Benchmark 1: Startup pre-computation ───────────────────────────────────
print("\n" + "=" * 55)
print("  AgriShield Task 7 — Skill Match Benchmark")
print("=" * 55)
print(f"\n[1/2] Pre-computing embeddings for {len(providers)} providers...")

t0 = time.time()
providers = precompute_provider_embeddings(providers)
startup_ms = (time.time() - t0) * 1000

status = "PASS" if startup_ms < 2000 else ("WARN" if startup_ms < 3000 else "FAIL")
print(f"      Time : {startup_ms:.0f}ms  [{status}]")
print(f"      Target: < 2000ms  |  Max: 3000ms")

# ── Benchmark 2: Per-request inference (10 runs, take average) ─────────────
FARMER_QUERY = "paton pe peela powder agaya hai"
RUNS = 10
print(f"\n[2/2] Per-request inference ({RUNS} runs) for query:")
print(f"      '{FARMER_QUERY}'")

t1 = time.time()
for _ in range(RUNS):
    batch_skill_scores(FARMER_QUERY, providers)
avg_ms = (time.time() - t1) * 1000 / RUNS

status2 = "PASS" if avg_ms < 50 else ("WARN" if avg_ms < 100 else "FAIL")
print(f"      Avg   : {avg_ms:.0f}ms  [{status2}]")
print(f"      Target: < 50ms   |  Max: 100ms")

# ── Summary ─────────────────────────────────────────────────────────────────
print("\n" + "-" * 55)
print("  Summary")
print("-" * 55)
print(f"  Startup pre-computation : {startup_ms:.0f}ms")
print(f"  Per-request avg         : {avg_ms:.0f}ms")
overall = "All benchmarks PASSED" if (startup_ms < 2000 and avg_ms < 50) else "Some benchmarks need attention"
print(f"\n  [{overall}]")
print("=" * 55 + "\n")
