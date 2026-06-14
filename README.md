# projectifAI

projectifAI is a Microsoft 365 Copilot declarative agent package that analyzes
project documents, grounds the result with a Foundry knowledge base, generates
an Azure DevOps-ready work structure, and recommends people for tasks based on
skills.

The Microsoft 365 app package is in [appPackage](appPackage/). Setup documents
are in [docs](docs/).

## What It Does

- Scans `.md`, `.txt`, `.json`, `.csv`, `.html`, and `.docx` project documents.
- Retrieves optional Foundry IQ / Azure AI Search knowledge-base context.
- Creates DevOps-ready Epic, User Story, and Task candidates.
- Infers required skills from document evidence.
- Matches people from a configurable skills file or knowledge-base export.
- Exposes Copilot actions through OpenAPI:
  - `scanProjectDocuments`
  - `createDevOpsStructure`
  - `syncDevOpsStructure`
- Keeps DevOps writes dry-run by default.

## Repository Layout

```text
appPackage/             Microsoft 365 Copilot app package files
projectifai/            Local action host and deterministic planning logic
docs/                   Setup, security, and DevOps MCP bridge documentation
samples/                Sample project documents and people-skill data
scripts/                Local validation, packaging, tunnel, and sideload helpers
```

## Quick Start

```powershell
cd C:\path\to\projectifAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python projectifai.py plan samples/project_docs --people-skills samples/people_skills.json --print-summary
```

Run the local action host:

```powershell
.\scripts\run_local_action_host.ps1
```

In another terminal:

```powershell
.\scripts\smoke_test_local.ps1
```

## Configuration

Copy [.env.example](.env.example) to `.env` and fill only the values you need:

```powershell
Copy-Item .env.example .env
```

Important environment variables:

```text
PROJECTIFAI_FOUNDRY_SEARCH_ENDPOINT
PROJECTIFAI_FOUNDRY_KNOWLEDGE_BASE
PROJECTIFAI_FOUNDRY_API_KEY
PROJECTIFAI_FOUNDRY_BEARER_TOKEN
PROJECTIFAI_FOUNDRY_QUERY_SOURCE_AUTHORIZATION
PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL
```

Do not commit `.env`, API keys, personal access tokens, bearer tokens, MCP
credentials, connection strings, or tenant-specific secrets.

## Microsoft 365 Copilot Package

Update the public HTTPS host in the app package:

```powershell
.\scripts\set_app_host.ps1 -BaseUrl "https://<your-public-action-host>"
```

Build the app package:

```powershell
.\scripts\package_m365_app.ps1
```

Output:

```text
dist/projectifAI-m365-appPackage.zip
```

Sideload through Microsoft 365 Agents Toolkit or Teams custom app upload:

```powershell
.\scripts\sideload_app.ps1
```

## DevOps MCP Sync

`syncDevOpsStructure` is dry-run by default. To create work items, deploy a
bridge that talks to your remote Azure DevOps MCP server and set:

```powershell
$env:PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL="https://<your-bridge-host>"
```

See [docs/devops_mcp_bridge.md](docs/devops_mcp_bridge.md).

## Validation

```powershell
python -m py_compile projectifai.py projectifai\agent.py projectifai\server.py projectifai\foundry_iq.py
python projectifai.py plan samples/project_docs --people-skills samples/people_skills.json --print-summary
.\scripts\package_m365_app.ps1
```
