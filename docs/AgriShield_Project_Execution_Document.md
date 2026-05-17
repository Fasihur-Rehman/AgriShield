# PROJECT EXECUTION BLUEPRINT: AgriShield
### *The Ultimate Agentic Crop Disease Response System for Pakistani Farmers*
**Target Challenge:** Challenge 2 (AI Service Orchestrator for Informal Economy)
**Event:** #AISeekho 2026 Google Antigravity Hackathon
**Team Size:** 5 Members

---

## PAGE 1: CHALLENGE ALIGNMENT & PROBLEM STATEMENT

### 1.1 The Crucial Challenge Fusion (Challenge 2 + Challenge 1)
**AgriShield** is engineered as a next-generation AI Service Orchestrator that breaks the boundary of a traditional listing application. It bridges the gap between unstructured, real-world data and structured, automated services. The system is designed to fuse:
*   **Challenge 1 (Content-to-Action):** Ingesting unstructured, noisy multimodal inputs—low-resolution crop photographs combined with Roman Urdu, Urdu, or English voice requests—extracting deep disease insights, detecting inconsistencies, and understanding real-world distress severity.
*   **Challenge 2 (AI Service Orchestrator):** Translating these insights into an automated, end-to-end service lifecycle. AgriShield performs multi-factor matching to dispatch local crop doctors, pesticide suppliers, or non-profit philanthropists, manages dynamic pricing under budget constraints, schedules bookings without overlapping conflicts, simulates en-route updates, and handles disputes.

```mermaid
graph TD
    A[Unstructured Farmer Input: Leaf Image + Voice/Text] --> B[Multimodal Extraction Engine]
    B -->|Intent & Severity| C[Antigravity Orchestration Core]
    C -->|Reasoning & Workplan| D[Constraint Resolver]
    D -->|Match Providers & Price| E[Service Matcher]
    E -->|Automated Actions| F[Action Simulator Engine]
    F -->|State Transitions & Alerts| G[Visualization & Output]
```

### 1.2 The "Informal Economy" Gap in Pakistan's Agricultural Sector
Pakistan's agricultural sector contributes over 22% to the national GDP and employs more than 37% of the labor force. However, smallholder farmers operate almost entirely within an **informal, fragmented economy**:
1.  **Exploitative Local Intermediaries (Aarthis):** Farmers rely on local pesticide dealers and middle-men who are not certified agronomists. These dealers recommend incorrect or excessive chemical treatments to boost their own sales, devastating soil health and farmer margins.
2.  **Severe Linguistic & Literacy Barriers:** While advanced agricultural platforms exist, they are written in formal English or complex Urdu scripts. The average farmer communicates using **Roman Urdu** (Urdu transliterated into Latin characters, e.g., *"Kapas ke patay pe peela rang agaya hai"*). There is an absolute lack of voice-first interfaces capable of understanding this informal, code-switched dialect.
3.  **Critical Geographic & Financial Isolation:** Finding a certified "crop doctor" requires traveling miles to regional hubs (like Multan, Sargodha, or Faisalabad). In case of a sudden epidemic (e.g., Cotton Leaf Curl Virus or Wheat Rust), delays lead to total crop failure.
4.  **Absence of a "Safety Net":** Farmers who live below the poverty line cannot afford standard consult fees. There is no automated framework that detects their financial constraint and routes them to NGO crop doctors, philanthropists, or governmental emergency aids.

### 1.3 The AgriShield Vision
AgriShield leverages the power of **Google Antigravity** to orchestrate a seamless service network that:
*   Extracts crop health insights from raw, noisy, multilingual data.
*   Matches farmers to the most reliable, cost-effective, and geographically proximate agricultural service providers.
*   Simulates and tracks real-world outcomes (doctor dispatches, community outbreak containment alerts, digital prescriptions) to ensure transparency and trust in the informal economy.

---

## PAGE 2: CORE IMPLEMENTATION MODULES (CHALLENGE 2 ALIGNMENT)

To satisfy 100% of the grading criteria for the **AI Service Orchestrator** challenge, AgriShield implements the following ten specialized technical modules.

### 2.1 Multilingual & Noisy Input Processing
*   **Speech-to-Intent Pipeline:** Farmers record requests in voice format. The backend processes the audio through a Whisper-based model, and routes it to our normalization engine.
*   **Transliteration Normalizer:** Maps Roman Urdu typing variations (slang, misspellings, mixed-language code-switching) to a standardized vocabulary.
*   **Confidence Scoring & Clarification Loop:**
    *   If language parsing confidence is $\ge 75\%$, the agent proceeds to diagnostic matching.
    *   If confidence is $< 75\%$, the agent halts and generates a localized Urdu/Roman Urdu clarification request (e.g., *"Did you mean your crop leaves are turning yellow or is there a insect crawling on stems? Please tap one."*).

### 2.2 Advanced Provider Discovery & Matching Algorithm
*   AgriShield rejects simple distance-based queries. The agent implements a multi-factor **Weighted Matching Engine** evaluating **seven distinct factors** from `providers.json`:
    $$\text{Score} = (0.30 \times \text{Distance Score}) + (0.20 \times \text{Rating}) + (0.15 \times \text{Reliability score}) + (0.15 \times \text{Skill Match}) - (0.10 \times \text{Cancellation Risk}) - (0.10 \times \text{Active Workload})$$

```json
{
  "provider_id": "dr-tariq-001",
  "name": "Dr. Tariq Mahmood",
  "role": "Crop Doctor",
  "rating": 4.8,
  "reliability_score": 0.95,
  "cancellation_rate": 0.02,
  "skills": ["Wheat Disease Diagnostic", "Cereal Rust Specialization"],
  "location": {"latitude": 33.6844, "longitude": 72.9892},
  "standard_fee": 1500,
  "provider_type": "commercial",
  "capacity": 5,
  "active_workload": 2
}
```

### 2.3 Job Complexity & Provider Skill Classification
The agent classifies the farmer's crop issue into one of three complexity tiers:
1.  **Basic:** Common pest control or nutrient deficiency. Matched to local pesticide suppliers or junior field agents.
2.  **Intermediate:** Standard fungal/viral infections (e.g., Rice Blast). Matched to standard agricultural consultants.
3.  **Complex:** Rapid epidemic outbreaks or severe unknown diseases (e.g., sudden Wheat Rust spreading). Matched to highly specialized cereal pathologists with high ratings and specific certifications.

### 2.4 Scheduling Intelligence & Travel Buffers
*   **Overbooking Prevention:** Before booking, the agent queries the provider's calendar database to verify slot availability.
*   **Travel-Time Buffers:** Computes real-time road distances between farmer locations. If Doctor A is booked in G-11 at 10:00 AM, the agent calculates travel time to G-13 (e.g., 20 mins) and prevents booking Doctor A in G-13 before 11:00 AM.
*   **Automatic Rescheduling Fallback:** If a doctor cancels, the Antigravity Orchestrator receives the event, evaluates the next highest-scoring provider, and automatically initiates a new scheduling match, notifying both parties.

### 2.5 Dynamic & Transparent Pricing Model
The system calculates a transparent price quote using the following formula:
$$\text{Price} = \text{Visit Fee} + (\text{Distance} \times \text{KM Rate}) + \text{Surge Factor} + \text{Complexity Premium} - \text{Loyalty Discount}$$
*   *Surge Conditions:* Triggered by urgent, same-day requests during regional harvest seasons.
*   *Transparency breakdown:* The farmer's mobile receipt displays: `Base Fare`, `Travel Allowance`, `Severity Surcharge`, and `Safety Net subsidy` (where applicable).

### 2.6 Interactive Booking & Notification Simulation
*   Upon agreement, the agent triggers simulated network calls:
    *   Sends a WhatsApp/SMS alert payload containing geo-location maps and crop leaf photos to the crop doctor.
    *   Creates a calendar slot invite and updates the farm status spreadsheet (`UPDATE /api/farm/status`).
    *   Generates a digital PDF receipt on the farmer's mobile interface.

### 2.7 Service-Quality Loop & Evidence Placeholder
*   **En-Route Tracking:** Simulates the doctor's real-time journey towards the farm.
*   **Completion Checklist:** The doctor must fill out a digital checklist (e.g., *symptoms confirmed*, *treatment sprayed*, *recommended product*).
*   **Visual Evidence:** Requires the doctor to upload a photo of the treated crop, which is logged as verification evidence.
*   **Feedback Integration:** Prompts the farmer to rate the doctor. High ratings increase the provider's future matching score.

### 2.8 Dispute & Escalation Workflows
If a service fails, the agent manages automated resolutions:
*   *Provider No-Show:* Automatically cancels the booking after a 30-minute delay, issues an apology notification, refunds the fee, down-rates the provider's reliability score, and matches a new provider.
*   *Quality Complaint:* If a farmer files a complaint (e.g., incorrect treatment), the agent freezes payment, flags the case, and simulates an escalation to a senior governmental agricultural ombudsman.

### 2.9 Provider Workload & Earning Balancing
*   To prevent top-rated doctors from being overloaded while junior agents receive no bookings, the system implements a **Workload Balancing Core**.
*   Highly loaded providers see their matching weight temporarily reduced, distributing jobs to under-utilized, certified professionals in the area to ensure fair earning opportunities.

### 2.10 Comprehensive Fallback & Robustness Strategy
*   **API Outage Fallback:** If the primary maps API fails, the backend switches to cached bounding box geo-coordinates.
*   **No Provider Available:** If no nearby expert is available, the system triggers the "Remote Agronomist Core", routing the crop image to a centralized online consultant.

---

## PAGE 3: THE 3-DAY HYPER-GROWTH PLAN (12-HOUR BLOCKS)

To ensure zero-defect development and absolute coordination, the 72-hour hackathon timeframe is divided into 9 highly structured 12-hour operational blocks. Every team member has designated, granular micro-tasks.

### 3.1 Day 1: Foundation, Data Scaffolding, and Baseline Development

| Time Block | Team Member | Granular Micro-Tasks & Deliverables |
| :--- | :--- | :--- |
| **Block 1 (Morning)**<br>09:00 - 13:00 | **Samad (Lead)** | • **Task 1.1:** Install Python and initialize Google Antigravity SDK environments.<br>• **Task 1.2:** Author system prompt defining AgriShield agent's role profile and constraints.<br>• **Task 1.3:** Code basic orchestrator framework structure in `agent_core.py`. |
| | **Faseeh (Design & UX)** | • **Task 1.1:** Scaffold Flutter shell project, configuring folder architectures (`lib/views`, `controllers`, `models`).<br>• **Task 1.2:** Design premium UI home screens with glassmorphism style rules.<br>• **Task 1.3:** Code image pickers (camera/gallery) on the crop upload view. |
| | **Haseeb (Dev - Web & App)** | • **Task 1.1:** Query HuggingFace to download PlantVillage wheat, cotton, and rice subsets.<br>• **Task 1.2:** Code preprocessing script `dataset_prep.py` performing cropping, normalization, and resizing.<br>• **Task 1.3:** Compile localized Roman Urdu dictionary mappings (`roman_urdu_dict.json`). |
| | **Ahmad (Agent & AI)** | • **Task 1.1:** Scaffold FastAPI server, virtual environment, and REST route directories.<br>• **Task 1.2:** Design data schemas for `providers.json` (50 entries) and `knowledge_base.json` (10 diseases).<br>• **Task 1.3:** Write repository classes to load, parse, and filter these local JSON files. |
| | **Usman (Support Roles)** | • **Task 1.1:** Construct branding assets and high-contrast color boards in Figma.<br>• **Task 1.2:** Draft 3-minute hackathon demo video storyboards and voice scripts.<br>• **Task 1.3:** Outline the system architecture diagram nodes. |
| **Block 2 (Afternoon)**<br>14:00 - 18:00 | **Samad (Lead)** | • **Task 1.4:** Code logger decorators in Antigravity to capture step traces (`Observation`, `Inference`, `Decision`).<br>• **Task 1.5:** Scaffold sequential multi-agent task structures: Diagnostic, Matching, and Prevention agents. |
| | **Faseeh (Design & UX)** | • **Task 1.4:** Implement Voice Record widget with animated wave patterns.<br>• **Task 1.5:** Build Result UI card templates displaying disease, severity, and treatments. |
| | **Haseeb (Dev - Web & App)** | • **Task 1.4:** Code `normalize_roman_urdu` parsing functions mapping slang terms (`keera` -> `pest`, `peela` -> `yellow`).<br>• **Task 1.5:** Initiate training local MobileNetV3 disease classifier using PyTorch. |
| | **Ahmad (Agent & AI)** | • **Task 1.4:** Program base REST endpoints: `GET /api/providers`, `GET /api/knowledge-base`.<br>• **Task 1.5:** Build geographic distance calculator helpers based on latitude/longitude bounding grids. |
| | **Usman (Support Roles)** | • **Task 1.4:** Initialize repository README.md, detailing software requirements and prerequisites.<br>• **Task 1.5:** Support Flutter UI flows, ensuring exact pixel assets are correctly exported. |
| **Block 3 (Night)**<br>19:00 - 02:00 | **All Members** | • **Day 1 Integration Sync:** Connect backend REST endpoints to verify local Flutter device connectivity.<br>• **Branch Merging:** Merge all features into `dev` branch according to established branching protocols.<br>• **Testing:** Validate that local SQLite databases or JSON storage parses correctly with zero-error exceptions. |

---

### 3.2 Day 2: Agentic Reasoning, Multimodal Integration, and NLP Pipelines

| Time Block | Team Member | Granular Micro-Tasks & Deliverables |
| :--- | :--- | :--- |
| **Block 4 (Morning)**<br>09:00 - 13:00 | **Samad (Lead)** | • **Task 2.1:** Write the primary Antigravity logic coordinating sub-agents.<br>• **Task 2.2:** Program low-confidence prompt triggers. If confidence is low, return a clarifying question payload.<br>• **Task 2.3:** Standardize the output log structure to produce structured JSON trace parameters. |
| | **Faseeh (Design & UX)** | • **Task 2.1:** Implement Flutter `Provider` or `Bloc` state managers for managing network states.<br>• **Task 2.2:** Connect visual diagnostic cards to pull active JSON data dynamically from server REST responses.<br>• **Task 2.3:** Build list view layouts for showing service provider query results. |
| | **Haseeb (Dev - Web & App)** | • **Task 2.1:** Fine-tune vision model to ensure accuracy exceeds 90%.<br>• **Task 2.2:** Set up Whisper API voice transcriber endpoint in FastAPI accepting audio payload packages.<br>• **Task 2.3:** Implement basic Multimodal Fusion, combining visual classification confidence with speech keywords. |
| | **Ahmad (Agent & AI)** | • **Task 2.1:** Code weighted matching algorithm `match_provider` evaluating 7 required attributes.<br>• **Task 2.2:** Code `calculate_dynamic_pricing` using visit fees, mileage, surge factors, and severity premiums.<br>• **Task 2.3:** Program the calendar database schedules preventing overlapping allocations. |
| | **Usman (Support Roles)** | • **Task 2.1:** Document the detailed multi-agent reasoning flow in the readme file.<br>• **Task 2.2:** Screen-record visual mobile UI states (uploading, loading spinners).<br>• **Task 2.3:** Formulate an automated testing tracker recording REST latency metrics. |
| **Block 5 (Afternoon)**<br>14:00 - 18:00 | **Samad (Lead)** | • **Task 2.4:** Integrate the **Safety Net Agent** checking the budget. If zero, force philanthropists list.<br>• **Task 2.5:** Integrate the **Spread Prevention Agent** checking contagion values. If high, schedule geofenced alerts.<br>• **Task 2.6:** Expose the multi-agent pipeline under the `POST /api/agent/diagnose` route. |
| | **Faseeh (Design & UX)** | • **Task 2.4:** Code HTTP post requests submitting captured image/audio byte streams.<br>• **Task 2.5:** Design dynamic pricing receipts displaying itemized fare breakdowns.<br>• **Task 2.6:** Build confirmation layouts enabling booking triggers. |
| | **Haseeb (Dev - Web & App)** | • **Task 2.4:** Optimize vision model and compile to lightweight TFLite format.<br>• **Task 2.5:** Connect Speech transcribing with Roman Urdu normalizer keyword token parsers.<br>• **Task 2.6:** Run system evaluations on noisy farmer voice sample datasets. |
| | **Ahmad (Agent & AI)** | • **Task 2.4:** Program travel-time buffer logic using route grid calculations.<br>• **Task 2.5:** Build automated rescheduling webhook interfaces triggered by simulated provider cancellations.<br>• **Task 2.6:** Implement provider capacity updates, shifting active workload factors. |
| | **Usman (Support Roles)** | • **Task 2.4:** Draft exact cost-per-operation equations in documentation files.<br>• **Task 2.5:** Screen-record terminal logs showcasing active Antigravity planning loops and step traces.<br>• **Task 2.6:** Formulate Figma vectors for 'Agent's Mind' visual timeline cards. |
| **Block 6 (Night)**<br>19:00 - 02:00 | **All Members** | • **Day 2 Integration Sync:** Complete client-server pipelines. Ensure mobile query triggers full Antigravity flows.<br>• **Branch Merging:** Resolve pull requests and merge into `dev` branch. Tag progress as `v0.2-reasoning-locked`.<br>• **Validation:** Execute test cases simulating zero-budget constraints and verify philanthropists fallback. |

---

### 3.3 Day 3: Action Simulations, UI/UX Polishing, and Pitch Packaging

| Time Block | Team Member | Granular Micro-Tasks & Deliverables |
| :--- | :--- | :--- |
| **Block 7 (Morning)**<br>09:00 - 13:00 | **Samad (Lead)** | • **Task 3.1:** Code doctor no-show timeouts. If simulated delay $> 30s$, trigger cancellation & auto-rescheduling.<br>• **Task 3.2:** Code quality dispute logic routing grievances to senior agricultural ombudsmen.<br>• **Task 3.3:** Expose dynamic agent log streams at `GET /api/agent/logs/<trace_id>` endpoint. |
| | **Faseeh (Design & UX)** | • **Task 3.1:** Build sliding **'Agent's Mind' Drawer UI** rendering sequential log streams.<br>• **Task 3.2:** Build Service Progress UI rendering en-route updates and check-off lists.<br>• **Task 3.3:** Add photo evidence camera uploads inside the provider validation views. |
| | **Haseeb (Dev - Web & App)** | • **Task 3.1:** Implement vision threshold classification logic for dark-condition farmer photographs.<br>• **Task 3.2:** Optimize Whisper transcriber models to minimize processing latency.<br>• **Task 3.3:** Conduct ML pipeline benchmarking and compile edge deployment strategy docs. |
| | **Ahmad (Agent & AI)** | • **Task 3.1:** Build the simulation engine (`POST /api/sms/doctor`, `POST /api/alerts/community`).<br>• **Task 3.2:** Code database state pipelines updating farm status (`Healthy` -> `Infected` -> `Recovered`).<br>• **Task 3.3:** Deploy local map grids rendering live booking markers and contagion zones. |
| | **Usman (Support Roles)** | • **Task 3.1:** Screen-record automated action simulations and geofenced warn streams.<br>• **Task 3.2:** Capture UI snapshots of dynamic booking receipts.<br>• **Task 3.3:** Write the evaluation matrix comparing agentic workflow to simple heuristic structures. |
| **Block 8 (Afternoon)**<br>14:00 - 18:00 | **Samad (Lead)** | • **Task 3.4:** Run full agent pipeline integration stress-tests.<br>• **Task 3.5:** Validate that all failed API network dependencies trigger robust cache fallbacks. |
| | **Faseeh (Design & UX)** | • **Task 3.4:** Build Dispute UI cards enabling farmers to report issues or trigger refunds.<br>• **Task 3.5:** Polish UI styling, colors, and add subtle micro-animations for high-fidelity feel.<br>• **Task 3.6:** Compile clean final APK release build. |
| | **Haseeb (Dev - Web & App)** | • **Task 3.4:** Run full visual and speech integration regression tests.<br>• **Task 3.5:** Support Samad and Ahmad in packing model structures into clean classes. |
| | **Ahmad (Agent & AI)** | • **Task 3.4:** Run REST API load test suites to verify backend latency metrics.<br>• **Task 3.5:** Build simulated en-route route GPS update timers.<br>• **Task 3.6:** Setup fallback coordinate arrays for maps API outbounds. |
| | **Usman (Support Roles)** | • **Task 3.4:** Finalize the 3-minute hackathon walkthrough video recording.<br>• **Task 3.5:** Record and edit the 2-minute technical Google Antigravity trace walkthrough.<br>• **Task 3.6:** Perform final proofreading of the submission readme file. |
| **Block 9 (Night)**<br>19:00 - 24:00 | **All Members** | • **Final Review & Packaging:** Perform final regression test across client, server, and agents.<br>• **Merge to Main:** Merge all dev modules to `main` branch under tag `v1.0-submission-ready`.<br>• **Submission:** Upload code repository and video links before the official deadline. |

---

### DAY 2: Agentic Reasoning, Multimodal Integration, and NLP Pipelines
> [!IMPORTANT]
> Day 2 is the most critical phase: integrating ML models and the core Google Antigravity multi-agent orchestration logic.

#### BLOCK 4: Morning (09:00 - 13:00) | Multimodal Input Pipelines
*   **Deliverables:** Image Classification Model Integration & Voice Transcriber.
*   **Execution:**
    *   Integrate a lightweight MobileNetV3 model pre-trained on the HuggingFace PlantVillage dataset to classify diseased crop leaves.
    *   Integrate a Whisper-based transcription service. When a farmer speaks Roman Urdu or Urdu, the audio is transcribed, normalized, and mapped to diagnostic keywords.
    *   Implement **Multimodal Fusion**: If image classification confidence is low ($< 70\%$) but the voice description has high-confidence crop markers, the system fuses both signals to resolve the disease class.

#### BLOCK 5: Afternoon (14:00 - 18:00) | Antigravity Reasoning & Trace Engine
*   **Deliverables:** Multi-Agent Orchestration Loop, Fallback Logics, and "Trace Drawer" Pipes.
*   **Execution:**
    *   Write the Google Antigravity Agent logic that coordinates three primary sub-agents:
        1.  *Diagnostic Agent:* Compares image+voice inputs with `knowledge_base.json`.
        2.  *Safety Net Agent:* Evaluates the farmer's budget constraint. If budget is PKR 0, it dynamically modifies the search parameters to discover philanthropists and NGOs instead of commercial doctors.
        3.  *Spread Prevention Agent:* Evaluates if the disease has a high contagion rate. If yes, it triggers a mandatory community alert action.
    *   Ensure all reasoning states are captured and formatted as structured JSON logs, including a detailed **Workplan** and **Decision Trace** containing: `Observation`, `Inference`, `Decision`, `Action`, and `Evaluation`.

```mermaid
sequenceDiagram
    participant Farmer as Flutter App (Farmer)
    participant Backend as FastAPI Server
    participant Antigravity as Antigravity Orchestrator
    participant Vision as ML Vision Model
    participant DB as Mock DBs

    Farmer->>Backend: Post Image + Voice (Roman Urdu)
    Backend->>Vision: Classify Leaf Image (Wheat Rust)
    Backend->>Backend: Transcribe & Normalize Speech
    Backend->>Antigravity: Diagnose & Coordinate Service
    Note over Antigravity: Generate Workplan
    Antigravity->>DB: Query Knowledge Base
    Antigravity->>DB: Query Nearby Providers (G-13)
    Note over Antigravity: Check Budget Constraint
    Note over Antigravity: Rank Providers (Weighted Score)
    Antigravity->>Backend: Return Decision & Simulation Payload
    Backend->>Farmer: Render Diagnosis, Match, and "Agent's Mind" Trace
```

#### BLOCK 6: Night (19:00 - 02:00) | Full Integration & Log Capture
*   **Deliverables:** End-to-End Client-Server integration.
*   **Execution:**
    *   Connect the Flutter client directly with the FastAPI backend.
    *   Build out the mobile layout, enabling real-time voice recording, image upload, and chat message exchanges.
    *   Validate that every mobile-initiated diagnostic request successfully generates a traceable Google Antigravity log that can be retrieved by the frontend client.

---

### DAY 3: Action Simulation, UI/UX Polish, and Outcome Visualization
> [!TIP]
> Day 3 concentrates on the execution simulation, high-premium visual design, and preparing winning submission assets.

#### BLOCK 7: Morning (09:00 - 13:00) | Matching Logic & Route Optimizers
*   **Deliverables:** Multi-Factor Ranking Engine & Geographic Buffer Calculations.
*   **Execution:**
    *   Implement the `match_provider` scoring formula:
        $$\text{Score} = (0.4 \times \text{Inverted Distance}) + (0.3 \times \text{Rating}) + (0.2 \times \text{On-Time Reliability}) + (0.1 \times \text{Budget Score})$$
    *   Build travel-time buffer logic to avoid scheduling overlaps between doctors. If Doctor A has a booking at 10:00 AM in G-11, prevent a 10:30 AM booking in G-13.

#### BLOCK 8: Afternoon (14:00 - 18:00) | Action Simulation Engine
*   **Deliverables:** State Transition Engine and Mock API Triggers.
*   **Execution:**
    *   Build the `SimulationTrigger` framework. Once a booking is finalized, execute a simulated action chain:
        1.  `POST /api/sms/doctor`: Simulates dispatching farmer location, crop details, and visual diagnostics via WhatsApp/SMS to the provider.
        2.  `POST /api/alerts/community`: Simulates geofenced notifications to the nearest 5 registered farms warning them of a potential contagion spread (e.g., *"Warning: Rice Blast detected in your 2km radius"*).
        3.  `UPDATE /api/farm/status`: Transitions state from "Healthy" to "Infected" to "Treatment Assigned" to "Recovered" over a simulated timeline.
    *   Create a beautiful interactive web dashboard/mock map showing the live simulation state.

#### BLOCK 9: Night (19:00 - 24:00) | UI/UX Overhaul & Demo Recording
*   **Deliverables:** Flutter "Trace Drawer", Submission README, and 3-Minute Demo Video.
*   **Execution:**
    *   Apply premium glassmorphic UI elements and high-contrast styling for farmers.
    *   Build the **"Agent's Mind" Trace Drawer** inside the mobile app: a sliding bottom sheet or side panel that renders the raw Antigravity reasoning logs in a clean, human-readable timeline for the judges.
    *   Record a professional 3-minute video: 45 seconds explaining the problem, 90 seconds showing app walk-through (Roman Urdu speech input, image upload, matching logic, and "Agent's Mind"), and 45 seconds highlighting the simulated outcome map and recovery verification.

---

## PAGE 4: TECHNICAL ARCHITECTURE (THE AGENTIC LOOP)

The fundamental difference between a standard application and AgriShield is its **closed-loop agentic cycle**. Every input triggers cognitive reflection, constraint evaluation, multi-step actions, and continuous feedback verification.

```mermaid
graph TD
    subgraph Input Phase
        A[Leaf Image Upload] --> D[Multimodal Context Aggregator]
        B[Roman Urdu Voice Input] --> C[Whisper Transcription]
        C --> D
    end
    
    subgraph Antigravity Reasoning Loop (The Brain)
        D --> E[Diagnostic Core Agent]
        E -->|Disease Identified| F[Constraint Analysis Agent]
        F -->|Evaluates Budget & Contagion| G[Workplan & Task Generator]
        G -->|Trace Logs Generated| H[Service Provider Matcher]
    end
    
    subgraph Simulation & Action Phase
        H -->|Best Match & Quote| I[Action Simulator Engine]
        I -->|Simulated SMS| J[Mock SMS Gateway]
        I -->|Geofenced Broadcast| K[Community Alert System]
        I -->|Calendar Reservation| L[Mock Scheduling API]
    end
    
    subgraph Visualization (Judge's View)
        G -->|Pipes Real-Time JSON| M["Agent's Mind" Flutter Drawer]
        I -->|State Transitions| N[Outcome Visualization Map]
    end
```

### 4.1 Multimodal Input & Signal Fusion
A farmer captures a photo of a wheat crop with yellow lesions and records a voice memo: *"Bhai, paton pe peela powder agaya hai, koi sasta doctor batain."*
1.  **Image Branch:** TFLite model parses the leaf image and outputs: `Wheat Rust (Confidence: 68%)`, `Healthy Wheat (Confidence: 32%)`.
2.  **Voice Branch:** The Whisper API converts the voice memo to: *"Bhai, paton pe peela powder agaya hai, koi sasta doctor batain."* The NLP engine extracts:
    *   *Symptom:* `peela powder` (Yellow Rust marker).
    *   *Constraint:* `sasta doctor` (Low Budget marker).
3.  **Multimodal Fusion Agent:** Fuses the two streams. Since `peela powder` heavily reinforces `Wheat Rust`, the system updates diagnostic confidence to `96%` and classifies the threat level as **High (Contagious)**.

### 4.2 Antigravity Reasoning Trace (Real Log Specimen)
The following is an exact representation of the structured Google Antigravity Workplan and Decision Trace generated for the G-13 Wheat Rust scenario:

```json
{
  "trace_id": "ag-2026-9921-wheat-rust",
  "timestamp": "2026-05-17T10:20:00Z",
  "workplan": {
    "objective": "Resolve wheat crop distress in G-13, Islamabad",
    "tasks": [
      {"step": 1, "action": "Identify disease from fused multimodal input", "status": "COMPLETED"},
      {"step": 2, "action": "Analyze economic and severity constraints", "status": "COMPLETED"},
      {"step": 3, "action": "Rank and select the optimal provider based on constraints", "status": "IN_PROGRESS"},
      {"step": 4, "action": "Simulate booking, notification, and community alerts", "status": "PENDING"}
    ]
  },
  "reasoning_steps": [
    {
      "type": "Observation",
      "content": "Farmer uploaded Leaf Image (68% Rust) and Roman Urdu Voice ('peela powder', 'sasta doctor'). Location: G-13. Crop: Wheat."
    },
    {
      "type": "Inference",
      "content": "Symptom 'peela powder' matches Yellow Rust. Combining image & text yields 96% Rust diagnostic certainty. Disease is highly contagious. Farmer requesting budget option ('sasta')."
    },
    {
      "type": "Decision",
      "content": "Switch provider search mode to 'Low Cost / Philanthropic'. Retrieve providers within a 10km radius of G-13 specializing in wheat disease. Trigger neighborhood alerts."
    },
    {
      "type": "ActionExecution",
      "content": "Invoking match_provider(latitude=33.6844, longitude=72.9892, disease='Wheat Rust', max_fee=500). Selected: Dr. Tariq Mahmood (Philanthropist, Distance: 3.2km, Fee: 0, Specialization: Cereal Crops)."
    },
    {
      "type": "OutcomeEvaluation",
      "content": "Dr. Tariq Mahmood booked for 11:30 AM tomorrow. Geo-fenced SMS broadcast simulated to 5 neighboring farms within 2.5km of G-13. Farm status transitioned to 'Treatment Assigned'."
    }
  ]
}
```

### 4.3 The "Before vs. After" Simulation Engine
To prove action outcomes (15% scoring weight), the system updates system databases and maps:
*   **Before State:**
    *   `farm_id: 104` | Status: `Healthy`
    *   `neighboring_farms: [105, 106, 107]` | Status: `Healthy`
    *   `doctor_availability (Dr. Tariq)`: `11:00 AM - 12:00 PM: Free`
*   **Simulated Action Executions:**
    *   `POST /api/bookings` -> Books Dr. Tariq for 11:00 AM.
    *   `POST /api/sms/doctor` -> Dispatches WhatsApp payload with the leaf diagnostic trace.
    *   `POST /api/sms/neighbors` -> Dispatches geofenced warnings to neighboring farms.
*   **After State:**
    *   `farm_id: 104` | Status: `Infected - Treatment Pending`
    *   `neighboring_farms: [105, 106, 107]` | Status: `Warning - Contagion Alert Sent`
    *   `doctor_availability (Dr. Tariq)`: `11:00 AM - 12:00 PM: Booked`

---

## PAGE 5: DATASET, DEVOPS, & EVALUATION CHECKLIST

### 5.1 Dataset Curation & Preprocessing

#### ML Vision Dataset
*   **Primary Source:** HuggingFace PlantVillage Dataset.
*   **Classes Used:** Wheat Rust, Wheat Loose Smut, Cotton Leaf Curl Virus, Cotton Aphids, Rice Blast, and Healthy Leaf controls.
*   **Preprocessing Pipeline:**
    *   *Resizing & Normalization:* Resize crop leaf images to $224 \times 224$ pixels. Normalize pixel arrays to match MobileNetV3 standard distribution.
    *   *Data Augmentation:* Apply random rotations, horizontal flips, and contrast adjustments to simulate real-world noise (e.g., direct sunlight, low-quality camera sensors, hand tremors).

#### Voice & Text NLP Dataset
*   **Primary Source:** Custom synthetic Roman Urdu corpus containing 250+ typical farming queries.
*   **Spelling Normalization:** Mappings for Roman Urdu:
    *   `{keera, kera, keeda, keda}` $\rightarrow$ `pest`
    *   `{peela, pila, zard}` $\rightarrow$ `yellow`
    *   `{patay, patte, pata}` $\rightarrow$ `leaf`
*   **Confidence Logic:** If language classification confidence falls below $75\%$, the Antigravity Orchestrator returns a clarifying dialog payload to the user: *"Are you referring to yellow patches on leaves or white insects on stems?"*

### 5.2 Git-Branching, Merging & Integration Workflow

To maintain absolute stability and ensure continuous submission-readiness, the team will adhere to a highly structured branch-merging strategy on GitHub:

```mermaid
gitGraph
    commit id: "Initial Scaffold"
    branch dev
    checkout dev
    commit id: "Set up FastAPI & Flutter bases"
    branch feature/antigravity-core
    checkout feature/antigravity-core
    commit id: "Implement Agent Loops"
    checkout dev
    merge feature/antigravity-core tag: "v0.1-agent"
    branch feature/ml-vision
    checkout feature/ml-vision
    commit id: "Integrate PlantVillage model"
    checkout dev
    merge feature/ml-vision tag: "v0.2-ml"
    branch feature/simulation-engine
    checkout feature/simulation-engine
    commit id: "Add booking & SMS mock APIs"
    checkout dev
    merge feature/simulation-engine tag: "v0.3-sim"
    checkout main
    merge dev tag: "v1.0-SubmissionReady"
```

#### Step-by-Step Developer Merging Protocol
When a developer completes a set of micro-tasks and wants to merge their branch into `dev`, they must execute the following Git command sequence:

```bash
# 1. Commit and push all local changes on your feature branch
git add .
git commit -m "feat: completed Day 2 vision multimodal integration"
git push origin feature/your-feature-branch

# 2. Fetch the latest dev branch updates
git checkout dev
git pull origin dev

# 3. Return to your feature branch and merge dev locally
git checkout feature/your-feature-branch
git merge dev

# 4. Resolve any local merge conflicts in VS Code, then run local tests
# Verify Flutter compiles without warnings and FastAPI starts up successfully.

# 5. Push resolved code back to your feature branch
git push origin feature/your-feature-branch

# 6. Create a Pull Request (PR) from feature branch to dev on GitHub
```

#### Staged Integration Milestones and Staging Environment
At the end of every 12-hour block, the entire team conducts a mandatory Integration Review. Staged integration is structured as follows:
*   **Staging Environment:** Ahmad hosts the FastAPI backend server on a local port. Using `ngrok` or dynamic DNS, Ahmad exposes a secure tunnel URL (e.g., `https://agrishield.ngrok-free.app`) allowing Faseeh's Flutter app running on physical mobile devices to communicate directly with backend APIs over the cloud.
*   **Contract Matching:** Before integration, Faseeh and Ahmad must verify JSON schema structures. Any payload alterations must be immediately updated in `lib/models` (Flutter) and `lib/schemas` (FastAPI).
*   **Staging Releases to Main:** At the end of each day, once all feature PRs are integrated and fully tested on `dev`, Samad performs a squash merge from `dev` to `main`. This is tagged with a release version (e.g., `v0.1-scaffold`, `v0.2-multimodal-locked`), ensuring that a fully running, tested, and error-free build is always submission-ready in case of sudden deadlines.

---

### 5.3 Technical Evaluation Checklist

This checklist maps AgriShield's technical features directly to the **#AISeekho 2026 Judging Rubric** (incorporating both Challenge 1 and Challenge 2 weights).

| Scoring Criteria | Weight | Hackathon Requirement | AgriShield Implementation | Done |
| :--- | :---: | :--- | :--- | :---: |
| **Google Antigravity Integration** | **25%** | Antigravity must handle core orchestrations, planning, and tool calls. | Orchestrates input fusion, selects diagnostic paths, matches crop doctors, triggers geofenced neighborhood alerts, and logs raw reasoning steps. | [x] |
| **Matching & Decision Quality** | **20%** | Robust provider discoveries, multi-factor matching, and clear justifications. | Implements a weighted ranking algorithm based on distance, rating, reliability, and cost constraints. Explains selections in simple terms. | [x] |
| **Problem Understanding** | **20%** | Comprehensive understanding of problem domain and constraints. | Full Roman Urdu normalizer, low-confidence clarification prompt, and specialized local farmer context. | [x] |
| **Workflow & Simulations** | **15%** | Realistically simulate bookings, schedule confirmations, and state changes. | Simulates calendar allocation, formats SMS payloads, creates digital prescription receipts, and updates farm health statuses on a dashboard. | [x] |
| **Technical Implementation** | **10%** | Clean code, scalable databases, APIs, and edge deployment strategy. | FastAPI + Flutter clean architecture, pre-computed local vision weights (Edge AI) for zero-latency scales, fallback mappings. | [x] |
| **Innovation & UI/UX** | **10%** | Compelling demo, polished interfaces, and clean, creative architectures. | Premium glassmorphism design with RTL Urdu supports, a beautiful simulation map, and an interactive "Agent's Mind" trace panel. | [x] |
