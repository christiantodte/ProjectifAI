# Microsoft 365 Enterprise Agent Alignment

projectifAI is structured as a Microsoft 365 Copilot declarative agent with an
OpenAPI action plugin.

## Copilot Capabilities

- OneDrive and SharePoint: source project documents.
- TeamsMessages and Email: context the user can reference in Copilot.
- People: user-facing people context for assignee review.
- OpenAPI actions: deterministic document scanning, DevOps planning, and sync
  preview/submit.

## Action Boundary

The Copilot agent reasons with the user. The action host performs deterministic
work:

- `scanProjectDocuments`: extracts project findings and evidence.
- `createDevOpsStructure`: creates Azure DevOps-ready work-item candidates.
- `syncDevOpsStructure`: dry-runs or submits through a server-side MCP bridge.

## Enterprise Controls

- Secrets stay outside the app package.
- The action host should be protected with Microsoft Entra ID for real tenant
  use.
- DevOps writes require explicit confirmation.
- The bridge owns Azure DevOps/MCP credentials and audit logging.
