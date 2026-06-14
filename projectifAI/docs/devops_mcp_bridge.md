# DevOps MCP Bridge

projectifAI is packaged for Microsoft 365 Copilot as an OpenAPI action host.
Copilot calls the action host over HTTPS. If your Azure DevOps MCP server is
remote, keep it behind a small bridge service so the Copilot action does not
need to know MCP credentials or tokens.

## Contract

Set this environment variable on the action host:

```powershell
$env:PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL="https://<your-bridge-host>"
```

The bridge should expose:

```http
POST /work-items/import
Content-Type: application/json
```

Request body:

```json
{
  "devops_structure": {
    "project_name": "Imported Project",
    "area_path": "Imported Project",
    "iteration_path": "Sprint 1",
    "work_items": []
  }
}
```

The bridge is responsible for authenticating to Azure DevOps or to the remote
MCP DevOps server, creating the actual work items, and returning the created
IDs/URLs. Do not put personal access tokens, connection strings, or MCP server
secrets in the app package.

## Copilot Safety Rule

Keep `dryRun` enabled until the user has explicitly approved:

- target Azure DevOps organization/project
- area path and iteration path
- work-item titles and types
- assignee mapping
- whether existing work items should be updated or only new items created
