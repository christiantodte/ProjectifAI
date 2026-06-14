# projectifAI - DevOps Structure Agent

projectifAI helps teams turn project source documents into Azure DevOps work
structures directly from Microsoft 365 Copilot.

## Flow

1. A user provides project documents from Microsoft 365 or paths visible to the
   action host.
2. projectifAI scans the documents and optionally retrieves Foundry knowledge
   base context.
3. The action host generates Epic, User Story, and Task candidates with source
   evidence.
4. Required skills are inferred from the task text and evidence.
5. People are matched from a skills source or knowledge-base export.
6. The user reviews the plan.
7. A dry-run or confirmed sync sends the structure to a DevOps MCP bridge.

## Safety Model

DevOps sync is dry-run by default. Real work-item creation requires explicit
confirmation and a configured server-side bridge. No secrets are stored in the
Microsoft 365 app package.
