# 🛡️ AgriShield (ایگری شیلڈ)
### *Autonomous Multimodal AI Service Orchestrator for Pakistan's Smallholder Farmers*
**Event:** #AISeekho 2026 Google Antigravity Hackathon  
**Target:** Challenge 2 (AI Service Orchestrator for the Informal Economy)  
**Core Framework:** Google Antigravity Multi-Agent Orchestration Engine

---

## 👥 The AgriShield Hackathon Dream Team & Git Branch Mapping
Our repository is organized with isolated developer branches mapped to specific team roles to enable zero-conflict parallel development:

| Team Member | Git Dev Branch | Role & Key Responsibilities |
| :--- | :--- | :--- |
| **Samad (Lead)** | `feature/samad-lead` | **Lead Architect:** Overall system orchestration logic, prompt engineering, agent state loops, and submission packaging. |
| **Faseeh (Design & UX)** | `feature/faseeh-design` | **UI/UX Engineer:** High-fidelity Flutter client interfaces, visual assets, glassmorphism templates, and simulated en-route maps. |
| **Haseeb (Dev - Web & App)** | `feature/haseeb-dev` | **Full Stack Developer:** Flutter application core integration, REST API connections, local TFLite model, and Whisper pipelines. |
| **Ahmad (Agent & AI)** | `feature/ahmad-ai` | **ML & Backend Engineer:** Weighted matching algorithms, scheduling matrices, travel buffers, dynamic pricing, and REST endpoints. |
| **Usman (Support Roles)** | `feature/usman-support` | **DevOps & QA:** Continuous integration pipelines, mock SMS/alert gateways, regression test suites, and documentation. |

*   **`main` Branch:** Locked submission branch. Fully verified, stable, and ready to deploy.
*   **`dev` Branch:** Integration branch. All features must pull `dev` locally, merge, resolve conflicts, and test before merging.

---

## 📂 Repository Directory Structure
The files are arranged formally to ensure high modularity and clean packaging:

```text
AgriShield/
├── data/                           # Active System Databases
│   ├── knowledge_base.json         # Crop disease diagnostics library
│   └── providers.json              # 50 registered crop doctors, suppliers, and NGOs
├── docs/                           # Project Planning & References
│   ├── AgriShield_Project_Execution_Document.docx  # Premium styled master plan
│   ├── AgriShield_Project_Execution_Document.md    # Markdown blueprint
│   └── Google_Antigravity_Hackathon_Challenges.pdf # Original hackathon guidelines
├── src/                            # Backend Application Code
│   └── scaffold_data.py            # Initial dataset parser scaffold script
├── archive/                        # Backups & Staging Context
│   ├── backup_context.txt          # Backup plain text staging dump
│   └── ...                         # Backup files
├── workspace_context.txt           # Consolidated Master Context (70.3 KB)
└── README.md                       # This Master Setup Guide
```

---

## 🚀 Step-by-Step Developer Git Protocol (Day 1 Start)
All team members must follow this workflow to maintain repository integrity:

1.  **Clone the Repository:**
    ```bash
    git clone <your-repository-url>
    cd AgriShield
    ```
2.  **Checkout and Pull the latest `dev` branch:**
    ```bash
    git checkout dev
    git pull origin dev
    ```
3.  **Create your dedicated feature branch:**
    *   *Example for Faseeh:*
        ```bash
        git checkout -b feature/faseeh-design
        ```
4.  **Implement your Block 1 Micro-Tasks:**
    *   Refer to Page 3 of **[AgriShield_Project_Execution_Document.md](docs/AgriShield_Project_Execution_Document.md)** for your exact deliverables.
5.  **Commit and Push your changes regularly:**
    ```bash
    git add .
    git commit -m "feat: complete scaffold of initial interfaces"
    git push origin feature/your-feature-branch
    ```
6.  **Merge via pull requests on GitHub into the `dev` branch.**

Let's build a winner! 🇵🇰🤖🌾
