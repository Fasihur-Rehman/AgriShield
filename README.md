# 🛡️ AgriShield (ایگری شیلڈ)

### *Autonomous Multimodal AI Service Orchestrator for Pakistan's Smallholder Farmers*

**Event:** #AISeekho 2026 Google Antigravity Hackathon  
**Target Challenge:** Challenge 2 (AI Service Orchestrator for the Informal Economy)  
**Core Framework:** Google Antigravity Multi-Agent Orchestration Engine

---

## 🌾 The Problem We Are Solving

Pakistan's agricultural sector represents 22% of national GDP and employs 37% of the workforce. However, smallholder farmers face compounding crises:
1. **Exploitative Intermediaries:** Uncertified pesticide dealers often give wrong advice to inflate their own sales.
2. **Language Barriers:** Farmers communicate in **Roman Urdu** (e.g., *"Kapas ke patay pe peela rang agaya hai"*), which existing platforms fail to understand.
3. **Geographic Isolation:** Certified "crop doctors" are hours away, and epidemic delays (like Wheat Rust) can cause total crop failure.
4. **No Safety Net:** Farmers below the poverty line cannot afford consultation fees, with no automated framework to route them to NGOs or government aid.

**AgriShield** solves all four issues via an agentic AI pipeline that speaks Roman Urdu, diagnoses crop diseases from photos, matches the best affordable certified provider, and simulates the full booking and dispatch lifecycle.

---

## 🚀 Key Features

* **Multimodal Fusion Engine:** Combines **MobileNetV3 TFLite** image classification with **Whisper** Roman Urdu voice transcriptions. Confidence scores from both modalities are fused to provide highly accurate diagnoses.
* **Intelligent 7-Agent Pipeline:** Powered by Google Antigravity, our system orchestrates 7 distinct agents to extract intent, diagnose, check safety nets, prevent disease spread, match providers, schedule, and price the service.
* **Safety Net Subsidies:** Automatically identifies farmers with low or zero budgets and exclusively routes them to philanthropists, NGOs, or government-subsidized doctors.
* **Geofenced Spread Prevention:** If a highly contagious disease (like Wheat Rust) is detected, the system triggers geofenced alerts to neighboring farms within a specific radius.
* **Fair Matching Engine:** Uses a 7-factor weighted algorithm (including Haversine distance, Bayesian ratings, semantic skill matching via MiniLM, and cancellation risk) to match the absolute best provider.
* **Dynamic Surge Pricing:** Adjusts consultation fees automatically based on distance, seasonal demand (Kharif/Rabi), urgency, and complexity, applying loyalty discounts or safety net subsidies where applicable.

---

## 🧠 The Agentic Architecture

AgriShield utilizes a sequential multi-agent pipeline with parallel emergency branches.

1. **IntentExtractionAgent:** Parses raw farmer input (Roman Urdu/English text or voice) and extracts structured intent (symptoms, budget, urgency).
2. **DiagnosticAgent:** Fuses image classification results with NLP symptom keywords to produce a single high-confidence crop disease diagnosis.
3. **SafetyNetAgent:** *(Conditional)* Modifies provider search parameters if the farmer's budget is critically low to exclusively target NGOs/Philanthropists.
4. **SpreadPreventionAgent:** *(Conditional)* Generates geofenced community alert payloads if the diagnosed disease has a high contagion rate.
5. **ProviderMatchAgent:** Runs the weighted multi-factor scoring algorithm against 50 registered providers and returns the top 3 matches with an AI-generated Urdu reasoning summary.
6. **SchedulingAgent:** Checks the selected provider's availability matrix (7-day × 14-hour block) and injects realistic travel buffers based on the provider's prior appointments.
7. **PricingAgent:** Computes the final transparent price quote using the dynamic pricing formula and generates an itemized receipt.
8. **SimulationAgent:** The final executor that triggers real-world simulated actions: API bookings, mock SMS dispatches, community alerts, and farm status updates.

---

## 🛠️ Tech Stack

* **Backend:** Python 3.11+, FastAPI, Uvicorn
* **ML / AI:** scikit-learn, scipy, numpy, pandas, TFLite, sentence-transformers
* **LLM Orchestration:** Google Antigravity (Gemini 3 Pro primary, Claude Sonnet 4.6 fallback)
* **Frontend:** Flutter (Dart), Web-Compatible UI, Provider state management
* **Data Storage:** Local JSON Knowledge Base & Provider registry, SQLite
* **Voice:** OpenAI Whisper (small)
* **UI/UX:** Glassmorphism UI, "Agent's Mind" Live Trace Drawer, Map views

---

## 📂 Repository Directory Structure

```text
AgriShield/
├── agrishield_app/                 # Flutter UI Application
├── data/                           # Active System Databases
│   ├── knowledge_base.json         # Crop disease diagnostics library
│   └── providers.json              # 50 registered crop doctors, suppliers, and NGOs
├── docs/                           # Project Planning & References
├── src/                            # FastAPI Backend Code
│   ├── agent_core.py               # Antigravity Orchestrator
│   ├── matching_engine.py          # Weighted scoring algorithms
│   ├── pricing_engine.py           # Dynamic price calculator
│   ├── scheduling_matrix.py        # Availability and travel buffers
│   └── simulation_engine.py        # Mock API triggers
├── models/                         # Local ML Models (e.g. MobileNet TFLite)
├── AGRISHIELD_CONTEXT.md           # Master Workspace Context
├── AGRISHIELD_AGENTS.md            # Agent Definitions & Playbook
└── README.md                       # This Setup Guide
```

---

## ⚙️ Running the Project

### 1. Run the FastAPI Backend
Ensure you have Python 3.11+ installed.
```bash
# Navigate to the project root
cd AgriShield-Orchestrator

# Install python dependencies
pip install -r requirements.txt

# Start the FastAPI server
uvicorn src.main:app --reload --port 8000
```
*(Alternatively, you can run `python src/scaffold_data.py` to test the data loading scaffold).*

### 2. Run the Flutter Frontend
Make sure Flutter is installed and set up for Web/Mobile.
```bash
# Navigate to the Flutter app directory
cd agrishield_app

# Get dependencies
flutter pub get

# Run on Chrome (simulating mobile view)
flutter run -d chrome --web-browser-flag "--window-size=390,844"
```

---

## 👥 The AgriShield Hackathon Dream Team

Our repository is organized with isolated developer branches mapped to specific team roles:

| Team Member | Git Dev Branch | Role & Key Responsibilities |
| :--- | :--- | :--- |
| **Samad (Lead)** | `feature/samad-lead` | **Lead Architect:** Overall system orchestration logic, prompt engineering, agent state loops, and submission packaging. |
| **Faseeh (Design & UX)** | `feature/fasih-design` | **UI/UX Engineer:** High-fidelity Flutter client interfaces, visual assets, glassmorphism templates, and simulated en-route maps. |
| **Haseeb (Dev - Web & App)** | `feature/haseeb-dev` | **Full Stack Developer:** Flutter application core integration, REST API connections, local TFLite model, and Whisper pipelines. |
| **Ahmad (Agent & AI)** | `feature/ahmad-ai` | **ML & Backend Engineer:** Weighted matching algorithms, scheduling matrices, travel buffers, dynamic pricing, and REST endpoints. |
| **Usman (Support Roles)** | `feature/usman-support` | **DevOps & QA:** Continuous integration pipelines, mock SMS/alert gateways, regression test suites, and documentation. |

Let's build a winner! 🇵🇰🤖🌾
