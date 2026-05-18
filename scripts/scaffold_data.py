# AgriShield Backend Core Scaffold
# Event: #AISeekho 2026 Google Antigravity Hackathon
# Team: Samad (Lead), Faseeh (UX), Haseeb (Dev), Ahmad (AI), Usman (Support)

import json
import os

print("Initializing AgriShield AI Service Orchestrator...")

def load_data():
    kb_path = os.path.join("..", "data", "knowledge_base.json")
    prov_path = os.path.join("..", "data", "providers.json")
    
    # Fallback path if run from root
    if not os.path.exists(kb_path):
        kb_path = "data/knowledge_base.json"
        prov_path = "data/providers.json"
        
    with open(kb_path, "r", encoding="utf-8") as f:
        kb = json.load(f)
    with open(prov_path, "r", encoding="utf-8") as f:
        providers = json.load(f)
        
    return kb, providers

if __name__ == "__main__":
    kb, providers = load_data()
    print(f"Loaded {len(kb['diseases'])} diseases and {len(providers['providers'])} active service providers successfully.")
