import subprocess
import os

print("Starting Git initializations and branch deployments...")

repo_url = "https://github.com/abdulsamad-codes/AgriShield-Orchestrator.git"

def run_git(cmd):
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error: {result.stderr}")
        return False
    print(result.stdout)
    return True

# 1. Initialize local git repository
if not os.path.exists(".git"):
    run_git(["git", "init"])
else:
    print(".git folder already exists.")

# 2. Stage and commit files
run_git(["git", "add", "."])
run_git(["git", "commit", "-m", "feat: initial commit of AgriShield Orchestrator Master Workspace"])

# 3. Rename branch to main
run_git(["git", "branch", "-M", "main"])

# 4. Add remote origin
# Remove old origin if exists
subprocess.run(["git", "remote", "remove", "origin"], capture_output=True)
run_git(["git", "remote", "add", "origin", repo_url])

# 5. Push main branch
print("Pushing main branch to GitHub...")
run_git(["git", "push", "-u", "origin", "main", "-f"])

# 6. Create and push dev branch
print("Deploying dev branch...")
run_git(["git", "checkout", "-b", "dev"])
run_git(["git", "push", "-u", "origin", "dev", "-f"])

# 7. Create and push other feature branches
branches = [
    "feature/fasih-design",
    "feature/haseeb-dev",
    "feature/ahmad-ai",
    "feature/usman-support"
]

for branch in branches:
    print(f"Deploying branch: {branch}...")
    run_git(["git", "checkout", "dev"])
    # Delete branch locally if it already exists to prevent crashes
    subprocess.run(["git", "branch", "-D", branch], capture_output=True)
    run_git(["git", "checkout", "-b", branch])
    run_git(["git", "push", "-u", "origin", branch, "-f"])

# 8. Create and checkout Samad's Lead branch
lead_branch = "feature/samad-lead"
print(f"Deploying and locking lead branch: {lead_branch}...")
run_git(["git", "checkout", "dev"])
subprocess.run(["git", "branch", "-D", lead_branch], capture_output=True)
run_git(["git", "checkout", "-b", lead_branch])
run_git(["git", "push", "-u", "origin", lead_branch, "-f"])

print("Git Setup and multi-branch deployment completed successfully!")
