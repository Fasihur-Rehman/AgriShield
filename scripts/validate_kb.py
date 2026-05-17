import json

data = json.load(open("data/knowledge_base.json", encoding="utf-8"))
required_fields = [
    "disease_id", "common_name", "urdu_name", "roman_urdu_markers",
    "model_class_label", "severity", "contagion_rate", "complexity_tier",
    "required_specialization", "recommended_treatment",
    "contagion_radius_km", "trigger_community_alert", "source_crops"
]

print(f"Total entries: {len(data)}\n")
errors = []
for d in data:
    did = d.get("disease_id", "UNKNOWN")
    missing = [f for f in required_fields if f not in d]
    if missing:
        errors.append(f"{did}: missing fields {missing}")
    if d.get("severity") not in ("LOW", "MEDIUM", "HIGH"):
        errors.append(f"{did}: invalid severity '{d.get('severity')}'")
    if d.get("complexity_tier") not in ("basic", "intermediate", "complex"):
        errors.append(f"{did}: invalid complexity_tier '{d.get('complexity_tier')}'")
    if not isinstance(d.get("contagion_rate"), float):
        errors.append(f"{did}: contagion_rate must be float, got {type(d.get('contagion_rate'))}")
    markers = d.get("roman_urdu_markers", [])
    if len(markers) < 3:
        errors.append(f"{did}: roman_urdu_markers has {len(markers)} entries (need >= 3)")
    rate = d.get("contagion_rate", 0)
    expected_alert = rate > 0.60
    if d.get("trigger_community_alert") != expected_alert:
        errors.append(f"{did}: trigger_community_alert should be {expected_alert} (rate={rate})")

if errors:
    print("VALIDATION FAILED:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL 10 ENTRIES VALID -- every field present and every rule satisfied!\n")
    for d in data:
        print(
            f"  [{d['severity']:6}] {d['common_name']:32} "
            f"rate={d['contagion_rate']:.2f}  alert={str(d['trigger_community_alert']):5}  "
            f"markers={len(d['roman_urdu_markers'])}"
        )
