# Security Notes

projectifAI may process sensitive project documents, people-skill data, Microsoft
365 context, and Azure DevOps work-item metadata.

## Secrets

Do not commit:

- Microsoft 365 credentials, tenant IDs, client secrets, or access tokens.
- Azure API keys, connection strings, Foundry credentials, or Search keys.
- Azure DevOps personal access tokens or MCP server credentials.
- Customer data, PII, proprietary documents, production configs, or `.env`.

Use environment variables for local development and Azure Key Vault or managed
identity for production.

## Authentication

For Microsoft 365 Copilot sideloading or real tenant use:

- Host the action API behind HTTPS.
- Protect the action host with Microsoft Entra ID.
- Keep MCP and Azure DevOps credentials server-side only.
- Use least-privilege Azure DevOps and Microsoft Graph permissions.
- Do not expose tokens in logs, URLs, Copilot responses, or app package files.

## DevOps Write Safety

Creating or updating Azure DevOps work items is consequential. projectifAI should
dry-run first and require explicit user confirmation of:

- organization, project, area path, and iteration path
- generated work-item titles, types, and parent relationships
- assignee recommendations and skill evidence
- create-only vs update behavior

## Data Protection

- Use TLS 1.2+ for all network traffic.
- Minimize persisted document content.
- Keep `runtime/`, `dist/`, caches, and local exports out of source control.
- Review generated plans before syncing to Azure DevOps.

## Responsible AI

projectifAI should explain:

- which document evidence drove each work item.
- which knowledge-base context was used.
- which skills were required.
- why a person was recommended for a task.
- whether a DevOps sync is dry-run or real.
