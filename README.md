# 🛡️ AgriShield (ایگری شیلڈ)
### *Autonomous Multimodal AI Service Orchestrator for Pakistan's Smallholder Farmers*
**Event:** #AISeekho 2026 Google Antigravity Hackathon  
**Target Challenge:** Challenge 2 (AI Service Orchestrator for the Informal Economy)  
**Core Framework:** Google Antigravity Multi-Agent Orchestration Engine

---

## 👥 The AgriShield Hackathon Dream Team & Git Branch Mapping
Our repository is organized with isolated developer branches mapped to specific team roles to enable zero-conflict parallel development:

| Team Member | Git Dev Branch | Role & Key Responsibilities |
| :--- | :--- | :--- |
| **Samad (Lead)** | `feature/samad-lead` | **Lead Architect:** Overall system orchestration logic, prompt engineering, agent state loops, and submission packaging. |
| **Faseeh (Design & UX)** | `feature/fasih-design` | **UI/UX Engineer:** High-fidelity Flutter client interfaces, visual assets, glassmorphism templates, and simulated en-route maps. |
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

## 🎓 THE ULTIMATE GIT & GITHUB MASTER CLASS (Team Setup Guide)
This section is a comprehensive, step-by-step tutorial designed to help all team members clone, develop on their branches, commit changes, and merge via Pull Requests (PRs) without any friction!

### 📍 Step 1: Initial Repository Clone
Open your terminal (Git Bash, PowerShell, or command prompt) and run:
```bash
# Clone the repository to your local machine
git clone https://github.com/abdulsamad-codes/AgriShield-Orchestrator.git

# Enter the project folder
cd AgriShield-Orchestrator
```

### 📍 Step 2: Checkout Your Assigned Feature Branch
Before writing a single line of code, **you must switch to your dedicated branch**. Never code on `main` or `dev` directly!
```bash
# Fetch all remote branches from GitHub
git fetch --all

# Switch to your dedicated developer branch (e.g., if you are Haseeb)
git checkout feature/haseeb-dev

# Confirm you are on the correct branch
git branch
```
*(The active branch will have an asterisk `*` next to it, e.g., `* feature/haseeb-dev`)*

---

### 💻 Step 3: Daily Development Workflow (Write, Test, Commit)
As you complete your micro-tasks outlined in **[AgriShield_Project_Execution_Document.md](docs/AgriShield_Project_Execution_Document.md)** (Page 3), use these commands:

1.  **Check your status:** See which files you modified or created.
    ```bash
    git status
    ```
2.  **Stage your changes:** Prepare the files for committing.
    ```bash
    git add .
    ```
3.  **Commit with a descriptive message:** Keep the commit history clean.
    ```bash
    git commit -m "feat: integrate PlantVillage TFLite disease model"
    ```
4.  **Push your branch to GitHub:**
    ```bash
    git push origin feature/your-branch-name
    ```

---

### 🔀 Step 4: The Pull Request & Merging Workflow (The Golden Rule)
To combine your completed tasks into our central `dev` branch, follow this protocol:

1.  **Sync with the latest `dev` updates:** Other team members may have pushed code. Update your branch locally first:
    ```bash
    # Switch to dev branch and pull the latest changes
    git checkout dev
    git pull origin dev

    # Switch back to your feature branch
    git checkout feature/your-branch-name

    # Merge dev into your feature branch locally
    git merge dev
    ```
2.  **Resolve Local Conflicts (if any):** If Git highlights merge conflicts, open the files in VS Code, select the correct code lines, save, and run:
    ```bash
    git add .
    git commit -m "merge: resolve conflicts with dev branch"
    git push origin feature/your-branch-name
    ```
3.  **Open a Pull Request (PR) on GitHub:**
    *   Go to our [GitHub Repository](https://github.com/abdulsamad-codes/AgriShield-Orchestrator).
    *   Click on **"Pull Requests"** $\rightarrow$ **"New Pull Request"**.
    *   Set **base: `dev`** and **compare: `feature/your-branch-name`**.
    *   Provide a clear summary of what you built and click **"Create Pull Request"**.
4.  **Lead Review & Merge:**
    *   **Samad (Lead)** will review the PR, verify the Antigravity traces, and click **"Merge Pull Request"**.
    *   Once merged, all developers must pull `dev` locally to stay up-to-date!

---

## 🛠️ Running & Testing Your First Scaffold Code
To verify your environment is working and the databases are loaded correctly, navigate to the root directory and run the scaffold script:
```bash
# Run from the root of the project
python src/scaffold_data.py
```
**Expected Console Output:**
```text
Initializing AgriShield AI Service Orchestrator...
Loaded 10 diseases and 50 active service providers successfully.
```

Let's build a winner! 🇵🇰🤖🌾
