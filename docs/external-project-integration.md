# External Project Integration & Local System Analysis

OpsPilot can analyze external software projects located on your Windows host (for example `D:\FlowForgeCloud`, `D:\MyBackend`, `D:\ECommerce`, or `D:\OpsPilot`) without mounting your entire Windows filesystem into Docker.

## 1. Security Boundaries
- **Outbound-Only Host Connector**: `integrations/local-project-connector/project_connector.py` runs on Windows and pushes bounded, read-only indexes over authenticated HTTP/HTTPS.
- **Explicit Directory Authorization**: Only directories explicitly passed via `--allow-dir` and registered with `consent_granted=true` and `read_only=true` are accessible.
- **Traversal & Secret Protection**: Rejects `..`, symlink/junction escapes, `.env*`, `*.pem`, `*.key`, `node_modules`, `.git`, `.venv`, `__pycache__`, `bin`, `obj`, `dist`, `build`, and redacts credentials before persistence.
- **No Code Execution / No Mutations**: Discovery uses static parsing (Python AST + regex) and read-only `git status/log/diff`; OpsPilot never modifies external source files.

## 2. Quick Start
1. Start OpsPilot:
   ```powershell
   .\scripts\start-opspilot.ps1
   ```
2. Start the Local Project Connector on Windows:
   ```powershell
   $env:OPSPILOT_PASSWORD="<YOUR_PASSWORD>"
   .\scripts\start-project-connector.ps1 -AllowDir "D:\FlowForgeCloud"
   ```
3. Open `/projects` in OpsPilot, click **Connect Project**, enter `FlowForgeCloud` and `D:\FlowForgeCloud`, and confirm read-only access.
4. Open the **AI Assistant** (`/`), select `FlowForgeCloud` in the **Project** dropdown, and ask in English or Vietnamese (e.g., *"Analyze the architecture of this project"* or *"Review latest Git changes"*).
