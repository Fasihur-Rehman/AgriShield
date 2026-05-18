"""
data/test_repositories.py
=========================
Smoke-tests for ProviderRepository and KnowledgeBaseRepository.
Run from the project root:  python data/test_repositories.py
"""
import sys
import os
from pathlib import Path

# Allow importing from src/
ROOT = Path(os.path.abspath(__file__)).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from repositories import ProviderRepository, KnowledgeBaseRepository

DATA = ROOT / "data"

# -----------------------------------------------------------------------
# Instantiate repositories (startup validation runs here)
# -----------------------------------------------------------------------
print("Loading repositories...")
provider_repo = ProviderRepository(DATA / "providers.json")
kb_repo = KnowledgeBaseRepository(DATA / "knowledge_base.json")
print("  Both repositories loaded without errors.\n")

# -----------------------------------------------------------------------
# Test 1 - count checks
# -----------------------------------------------------------------------
providers = provider_repo.load_all()
assert len(providers) == 50, f"Expected 50 providers, got {len(providers)}"
print(f"[PASS] load_all(): {len(providers)} providers")

diseases = kb_repo.load_all()
assert len(diseases) == 10, f"Expected 10 diseases, got {len(diseases)}"
print(f"[PASS] load_all(): {len(diseases)} diseases")

# -----------------------------------------------------------------------
# Test 2 - get_by_id
# -----------------------------------------------------------------------
p = provider_repo.get_by_id("prov-001")
assert p is not None, "prov-001 should exist"
assert p.name, "Provider name should not be empty"
print(f"[PASS] get_by_id('prov-001') -> {p.name}")

d = kb_repo.get_by_id("wheat-rust-001")
assert d is not None, "wheat-rust-001 should exist"
assert d.common_name == "Wheat Yellow Rust"
print(f"[PASS] get_by_id('wheat-rust-001') -> {d.common_name}")

# -----------------------------------------------------------------------
# Test 3 - get_by_model_label
# -----------------------------------------------------------------------
d2 = kb_repo.get_by_model_label("Wheat___Yellow_Rust")
assert d2 is not None, "Model label 'Wheat___Yellow_Rust' should match"
assert d2.disease_id == "wheat-rust-001"
print(f"[PASS] get_by_model_label('Wheat___Yellow_Rust') -> {d2.disease_id}")

# -----------------------------------------------------------------------
# Test 4 - match_by_symptoms
# -----------------------------------------------------------------------
matched = kb_repo.match_by_symptoms(["peela", "zang", "powder"])
assert matched is not None, "Should find a disease for these symptoms"
assert matched.disease_id == "wheat-rust-001", f"Expected wheat-rust-001, got {matched.disease_id}"
print(f"[PASS] match_by_symptoms(['peela','zang','powder']) -> {matched.common_name}")

# -----------------------------------------------------------------------
# Test 5 - filter_by_type
# Note: current providers.json has 'commercial' and 'philanthropist' types.
# -----------------------------------------------------------------------
philanthropists = provider_repo.filter_by_type("philanthropist")
assert len(philanthropists) > 0, "There should be at least one philanthropist provider"
assert all(p.provider_type == "philanthropist" for p in philanthropists)
print(f"[PASS] filter_by_type('philanthropist') -> {len(philanthropists)} providers")

commercials = provider_repo.filter_by_type("commercial")
assert len(commercials) > 0, "There should be at least one commercial provider"
print(f"[PASS] filter_by_type('commercial') -> {len(commercials)} providers")

# -----------------------------------------------------------------------
# Test 6 - filter_by_radius (Islamabad G-13: 33.6844, 72.9892, 10 km)
# -----------------------------------------------------------------------
nearby = provider_repo.filter_by_radius(33.6844, 72.9892, 10.0)
print(f"[PASS] filter_by_radius(33.6844, 72.9892, 10 km) -> {len(nearby)} providers within 10 km")

# -----------------------------------------------------------------------
# Test 7 - availability_matrix shape
# -----------------------------------------------------------------------
for p in providers:
    assert len(p.availability_matrix) == 7, f"{p.provider_id} matrix should have 7 rows"
    for row in p.availability_matrix:
        assert len(row) == 14, f"{p.provider_id} matrix row should have 14 cols"
print("[PASS] All 50 providers have valid 7x14 availability_matrix")

print("\n[OK] All tests passed!")
