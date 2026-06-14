# projectifAI Setup Walkthrough

Follow this checklist to prepare the repo for GitHub and Microsoft 365 Copilot.

## 1. Local Validation

```powershell
cd projectifAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m py_compile projectifai.py projectifai\agent.py projectifai\server.py projectifai\foundry_iq.py
python projectifai.py plan samples/project_docs --people-skills samples/people_skills.json --print-summary
```

Expected result: JSON with `summary` and a positive `devops_structure` work-item
count.

## 2. Configure Foundry Knowledge Base

Copy the template:

```powershell
Copy-Item .env.example .env
```

Set these in `.env` or in your deployment environment:

```powershell
$env:PROJECTIFAI_FOUNDRY_SEARCH_ENDPOINT="https://<your-search-service>.search.windows.net"
$env:PROJECTIFAI_FOUNDRY_KNOWLEDGE_BASE="<your-knowledge-base-name>"
$env:PROJECTIFAI_FOUNDRY_API_KEY="<your-api-key>"
```

Use managed identity or bearer-token auth where possible. Never commit real
values.

## 3. Run Local Action Host

```powershell
.\scripts\run_local_action_host.ps1
```

In another terminal:

```powershell
.\scripts\smoke_test_local.ps1
```

## 4. Connect DevOps MCP

Deploy or configure a bridge for your remote DevOps MCP server. Then set:

```powershell
$env:PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL="https://<your-bridge-host>"
```

Keep `dryRun` enabled during testing. Only execute sync after reviewing the
generated work items and assignees.

## 5. Configure Public HTTPS Host

The Copilot app package needs an HTTPS action-host URL. You can use Azure App
Service, Azure Container Apps, or a dev tunnel for local testing.

```powershell
.\scripts\set_app_host.ps1 -BaseUrl "https://<your-public-action-host>"
```

## 6. Build Microsoft 365 App Package

```powershell
.\scripts\package_m365_app.ps1
```

Output:

```text
dist/projectifAI-m365-appPackage.zip
```

## 7. Sideload

Use Microsoft 365 Agents Toolkit in VS Code or Teams custom app upload. Test
these prompts in Copilot:

- Analyze this project document and create an Azure DevOps work breakdown.
- Match people to the generated tasks based on skills.
- Preview the Azure DevOps sync payload before creating work items.

## 8. GitHub Readiness

Before pushing:

```powershell
git status --short
git diff --check
```

Confirm that no `.env`, tokens, keys, generated packages, runtime logs, or cache
files are staged.
