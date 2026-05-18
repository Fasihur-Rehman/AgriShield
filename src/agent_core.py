# AgriShield Antigravity Multi-Agent Orchestration Core
# Target Challenge: Challenge 2 (AI Service Orchestrator for Pakistan's Informal Economy)
# Role: Lead Agent Core (Samad's Day 1 Deliverable)

import os
import json
import datetime
import math

class AntigravityAgent:
    """Base class for Google Antigravity cognitive sub-agents."""
    def __init__(self, name: str, role: str):
        self.name = name
        self.role = role

    def log_step(self, step_type: str, content: str):
        """Standardized Antigravity step trace logging format."""
        return {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
            "agent": self.name,
            "type": step_type,
            "content": content
        }


class DiagnosticAgent(AntigravityAgent):
    """Sub-agent responsible for fusing visual leaf diagnostics with Roman Urdu voice contexts."""
    def __init__(self, knowledge_base_path: str):
        super().__init__("Diagnostic Agent", "Crop Pathologist")
        self.kb_path = knowledge_base_path
        self.knowledge_base = self._load_kb()

    def _load_kb(self):
        if os.path.exists(self.kb_path):
            with open(self.kb_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def diagnose(self, image_label: str, image_confidence: float, voice_text: str):
        """Fuses low-confidence vision classification with voice symptom markers."""
        trace = []
        trace.append(self.log_step("Observation", 
            f"Ingested leaf image (Label: {image_label}, Confidence: {image_confidence*100:.1f}%) "
            f"and Roman Urdu voice input ('{voice_text}')."))

        # Simple Roman Urdu Keyword Normalizer
        voice_normalized = voice_text.lower()
        keywords = {
            "peela": "peela", "pila": "peela", "zard": "peela",
            "patay": "patay", "patta": "patay", "patte": "patay",
            "keera": "keere", "keeda": "keere", "sundee": "caterpillar",
            "rust": "rust", "blast": "blast", "smut": "smut", "powder": "powder"
        }
        
        extracted_markers = []
        for word, translation in keywords.items():
            if word in voice_normalized:
                extracted_markers.append(translation)

        trace.append(self.log_step("Inference", 
            f"Speech parser extracted localized markers: {extracted_markers}."))

        # Signal Fusion Logic
        matched_disease = None
        severity = "Medium"
        contagion_rate = 0.4
        diagnostic_certainty = image_confidence

        for disease in self.knowledge_base:
            disease_name = disease.get("common_name", "")
            # roman_urdu_markers is a list of strings
            smarkers = [m.lower() for m in disease.get("roman_urdu_markers", [])]
            
            # Substring match for disease name OR strong keyword symptom matches
            symptom_matches = sum(1 for m in extracted_markers if any(m in sm for sm in smarkers))
            
            # Match if vision label is inside disease name (e.g. "Wheat Rust" inside "Wheat Yellow Rust")
            vision_match = False
            if disease_name and image_label:
                vision_match = (image_label.lower() in disease_name.lower()) or (disease_name.lower() in image_label.lower())
            
            if vision_match:
                matched_disease = disease
                if symptom_matches > 0:
                    # Multimodal Fusion Reinforcement: Boost confidence if voice matches vision
                    diagnostic_certainty = min(0.98, image_confidence + 0.25)
                break
            elif symptom_matches >= 2:
                # Fallback: Voice keywords override low-confidence vision classification
                matched_disease = disease
                diagnostic_certainty = 0.80
                break

        if matched_disease:
            severity = matched_disease.get("severity", "Medium")
            # Map contagion rate float/string
            crate = matched_disease.get("contagion_rate", 0.4)
            if isinstance(crate, (int, float)):
                contagion_rate = float(crate)
            else:
                rate_map = {"High": 0.85, "Medium": 0.50, "Low": 0.20}
                contagion_rate = rate_map.get(str(crate), 0.4)
                
            treatment = matched_disease.get("recommended_treatment", "Consult local expert")
            
            trace.append(self.log_step("Decision", 
                f"Successfully fused signals. Diagnosed '{matched_disease.get('common_name')}' "
                f"with {diagnostic_certainty*100:.1f}% certainty. Severity: {severity}. Contagion Rate: {contagion_rate}."))
        else:
            trace.append(self.log_step("Decision", 
                "Low parse confidence. Generating localized Roman Urdu clarification query..."))
            return {
                "success": False,
                "clarification_required": True,
                "query": "Bhai, kya apke paton pe peela powder hai ya safaid keeray hain? Barahe meherbani tap karein.",
                "trace": trace
            }

        return {
            "success": True,
            "disease_name": matched_disease.get("common_name"),
            "severity": severity,
            "contagion_rate": contagion_rate,
            "treatment": treatment,
            "certainty": diagnostic_certainty,
            "trace": trace
        }


class SafetyNetAgent(AntigravityAgent):
    """Sub-agent enforcing the financial protection net. Switches matching to NGOs/Philanthropists if budget is zero."""
    def __init__(self):
        super().__init__("Safety Net Agent", "Financial Advisor")

    def evaluate_budget(self, budget: float, providers: list):
        """Filters service providers based on the farmer's budget constraint."""
        trace = []
        trace.append(self.log_step("Observation", f"Farmer declared budget: PKR {budget}."))

        if budget <= 0:
            trace.append(self.log_step("Inference", 
                "Zero budget declared. Farmer is financially vulnerable. Activating Social Safety Net..."))
            
            # Switch search parameter to NGOs & Philanthropists (free services)
            filtered = [p for p in providers if p.get("provider_type") in ["ngo", "philanthropist"] or p.get("standard_fee") == 0]
            
            trace.append(self.log_step("Decision", 
                f"Successfully rerouted query to discovery engine. Shifting discovery mode to 'Social Safety Net'. "
                f"Filtered to {len(filtered)} free/NGO providers."))
            return filtered, "Safety Net Subsidy Applied", trace
        else:
            trace.append(self.log_step("Inference", "Standard commercial matching mode active."))
            filtered = [p for p in providers if p.get("standard_fee") <= budget * 1.5]
            trace.append(self.log_step("Decision", 
                f"Discovered {len(filtered)} eligible service providers within standard pricing threshold."))
            return filtered, "Commercial", trace


class SpreadPreventionAgent(AntigravityAgent):
    """Sub-agent monitoring crop disease contagion. Triggers neighborhood geofenced alerts for rapid containment."""
    def __init__(self):
        super().__init__("Spread Prevention Agent", "Epidemiologist")

    def check_outbreak(self, location: dict, disease_name: str, contagion_rate: float, neighboring_farms: list):
        """Analyzes contagion risk and prepares neighborhood geofenced alert payloads."""
        trace = []
        trace.append(self.log_step("Observation", 
            f"Analyzing outbreak spread for '{disease_name}' with contagion factor: {contagion_rate}."))

        if contagion_rate >= 0.70:
            trace.append(self.log_step("Inference", 
                f"Contagion factor ({contagion_rate}) exceeds high-epidemic threshold (70%). Outbreak warning triggered!"))
            
            alert_targets = []
            for farm in neighboring_farms:
                # Calculate distance between farmer location and neighboring farm
                lat1, lon1 = location.get("latitude"), location.get("longitude")
                lat2, lon2 = farm.get("latitude"), farm.get("longitude")
                
                # Haversine distance simulation
                distance = math.sqrt((lat1-lat2)**2 + (lon1-lon2)**2) * 111.0 # approx km
                if distance <= 2.5: # 2.5km geofence
                    alert_targets.append(farm.get("name"))

            trace.append(self.log_step("Decision", 
                f"Geofenced alert compiled. Triggering simulated SMS warnings to {len(alert_targets)} farms "
                f"within 2.5km radius to prevent crop rust spread."))
            
            return {
                "alert_triggered": True,
                "targets": alert_targets,
                "message": f"Waba Alert: {disease_name} has been detected in your 2.5km radius. Please inspect your wheat crops immediately.",
                "trace": trace
            }
        else:
            trace.append(self.log_step("Inference", f"Contagion factor ({contagion_rate}) is below epidemic levels. Standard containment guidelines issued."))
            return {
                "alert_triggered": False,
                "targets": [],
                "message": "Standard pest containment advised.",
                "trace": trace
            }


class AgriShieldOrchestrator(AntigravityAgent):
    """Master AI Service Orchestrator core (Google Antigravity). Coordinates diagnostic, matching, and prevention loops."""
    def __init__(self, data_dir: str = "data"):
        super().__init__("AgriShield Orchestrator", "Master Service Architect")
        self.data_dir = data_dir
        self.diagnostic_agent = DiagnosticAgent(os.path.join(data_dir, "knowledge_base.json"))
        self.safety_agent = SafetyNetAgent()
        self.prevention_agent = SpreadPreventionAgent()
        
    def _load_providers(self):
        path = os.path.join(self.data_dir, "providers.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def orchestrate(self, image_label: str, image_confidence: float, voice_text: str, budget: float, location: dict, neighboring_farms: list):
        """Executes the closed cognitive loop: Ingestion -> Reason -> Plan -> Simulate Action -> Outcome State."""
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        trace_id = f"ag-trace-{int(datetime.datetime.now(datetime.timezone.utc).timestamp())}"
        
        # 1. Initialize Workplan
        workplan = {
            "trace_id": trace_id,
            "timestamp": timestamp,
            "objective": f"Orchestrate crop diagnostic & match services for farm at Lat {location.get('latitude')}, Lon {location.get('longitude')}",
            "tasks": [
                {"step": 1, "action": "Fusing leaf image with speech markers", "status": "PENDING"},
                {"step": 2, "action": "Evaluating dynamic pricing & budget constraints", "status": "PENDING"},
                {"step": 3, "action": "Selecting & ranking optimal service providers", "status": "PENDING"},
                {"step": 4, "action": "Triggering scheduling confirmations & neighborhood spread containment", "status": "PENDING"}
            ]
        }
        
        cognitive_traces = []
        
        # Step 1: Diagnose
        workplan["tasks"][0]["status"] = "IN_PROGRESS"
        diag_res = self.diagnostic_agent.diagnose(image_label, image_confidence, voice_text)
        cognitive_traces.extend(diag_res["trace"])
        
        if not diag_res["success"]:
            workplan["tasks"][0]["status"] = "FAILED"
            return {
                "success": False,
                "workplan": workplan,
                "traces": cognitive_traces,
                "clarification": diag_res["query"]
            }
        
        workplan["tasks"][0]["status"] = "COMPLETED"
        
        # Step 2: Safety Net & Budget Constraints
        workplan["tasks"][1]["status"] = "IN_PROGRESS"
        providers = self._load_providers()
        eligible_providers, pricing_mode, safety_trace = self.safety_agent.evaluate_budget(budget, providers)
        cognitive_traces.extend(safety_trace)
        workplan["tasks"][1]["status"] = "COMPLETED"
        
        # Step 3: Weighted Multi-Factor Matching
        workplan["tasks"][2]["status"] = "IN_PROGRESS"
        best_match = None
        highest_score = -1.0
        selected_distance = 0.0
        
        # Multi-Factor Scoring loop
        # Score = (0.3*Dist) + (0.2*Rating) + (0.15*Reliability) + (0.15*Skill) - (0.1*CancelRisk) - (0.1*Workload)
        matching_traces = []
        for p in eligible_providers:
            # Lat/Lon Distance with safe fallbacks
            lat1 = location.get("latitude", 33.6844)
            lon1 = location.get("longitude", 72.9892)
            lat2 = p.get("location", {}).get("latitude", 0.0)
            lon2 = p.get("location", {}).get("longitude", 0.0)
            distance = math.sqrt((lat1-lat2)**2 + (lon1-lon2)**2) * 111.0
            
            # Normalizing distance score (1.0 for close, 0.0 for >20km)
            distance_score = max(0.0, 1.0 - (distance / 20.0))
            rating = p.get("rating", 3.0) / 5.0 # Normalized to 1
            reliability = p.get("reliability_score", 0.70)
            
            # Skill Alignment check
            skills = [s.lower() for s in p.get("skills", [])]
            skill_score = 1.0 if any(diag_res["disease_name"].lower() in s for s in skills) else 0.5
            
            cancellation_risk = p.get("cancellation_rate", 0.10)
            workload = p.get("active_workload", 0) / p.get("capacity", 5) # Normalized load
            
            score = (0.30 * distance_score) + (0.20 * rating) + (0.15 * reliability) + (0.15 * skill_score) - (0.10 * cancellation_risk) - (0.10 * workload)
            
            if score > highest_score:
                highest_score = score
                best_match = p
                selected_distance = distance
                
        if best_match:
            cognitive_traces.append(self.log_step("ActionExecution", 
                f"Ranked {len(eligible_providers)} providers. Selected optimal match: '{best_match.get('name')}' "
                f"(Type: {best_match.get('provider_type')}, Distance: {selected_distance:.2f}km, Weighted Match Score: {highest_score:.2f})."))
        else:
            cognitive_traces.append(self.log_step("ActionExecution", 
                "No local provider found. Activating Remote Agronomist Fallback Core..."))
            best_match = {"name": "Government Agriculture Helpdesk (Remote)", "standard_fee": 0, "provider_type": "government"}
            
        workplan["tasks"][2]["status"] = "COMPLETED"
        
        # Step 4: Spread Prevention Geofenced Alerting
        workplan["tasks"][3]["status"] = "IN_PROGRESS"
        prevention_res = self.prevention_agent.check_outbreak(
            location, diag_res["disease_name"], diag_res["contagion_rate"], neighboring_farms
        )
        cognitive_traces.extend(prevention_res["trace"])
        workplan["tasks"][3]["status"] = "COMPLETED"
        
        # Dynamic Pricing breakdown
        visit_fee = best_match.get("standard_fee", 0)
        complexity_premium = 200 if diag_res["severity"] == "High" else 0
        travel_allowance = int(selected_distance * 30) if best_match.get("provider_type") == "commercial" else 0
        subsidy = visit_fee if pricing_mode == "Safety Net Subsidy Applied" else 0
        total_fare = max(0, visit_fee + complexity_premium + travel_allowance - subsidy)
        
        billing_breakdown = {
            "pricing_mode": pricing_mode,
            "base_visit_fee": visit_fee,
            "complexity_premium": complexity_premium,
            "travel_allowance": travel_allowance,
            "subsidy_applied": subsidy,
            "total_fare_pkr": total_fare
        }
        
        # Compile simulated action outcomes
        outcomes = {
            "booking_confirmed": True,
            "matched_provider": best_match.get("name"),
            "provider_type": best_match.get("provider_type"),
            "disease_diagnosed": diag_res["disease_name"],
            "severity": diag_res["severity"],
            "billing": billing_breakdown,
            "community_alerts": prevention_res
        }
        
        return {
            "success": True,
            "workplan": workplan,
            "traces": cognitive_traces,
            "outcomes": outcomes
        }


# Quick Local Smoke Test
if __name__ == "__main__":
    print("Executing local core orchestrator test...")
    orchestrator = AgriShieldOrchestrator(data_dir="data")
    
    # Mock Ingested data
    mock_location = {"latitude": 33.6844, "longitude": 72.9892} # G-13 Islamabad
    mock_neighbors = [
        {"name": "Zarai Farm G-13/1", "latitude": 33.6821, "longitude": 72.9870},
        {"name": "Sajid Cereal Lands", "latitude": 33.6900, "longitude": 72.9920},
        {"name": "Pindi Agriculture Hub", "latitude": 33.6000, "longitude": 72.8000} # Out of geofence
    ]
    
    # Scenario: High-contagion Wheat Rust crop diagnostic with zero budget
    res = orchestrator.orchestrate(
        image_label="Wheat Rust",
        image_confidence=0.68,
        voice_text="Bhai paton pe peela powder agaya hai sasta ilaaj batao",
        budget=0,
        location=mock_location,
        neighboring_farms=mock_neighbors
    )
    
    print("\n=== SYSTEM DECISION TRACE ===")
    for t in res.get("traces", []):
        print(f"[{t['agent']} - {t['type']}]: {t['content']}")
        
    print("\n=== SIMULATED ACTION OUTCOMES ===")
    print(json.dumps(res.get("outcomes"), indent=2))
