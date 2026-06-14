# GitHub and Copilot Submission Checklist

## Repository

- [ ] `.env` is not present or not staged.
- [ ] `runtime/`, `dist/`, caches, and local logs are not staged.
- [ ] [.env.example](../.env.example) contains placeholders only.
- [ ] [README.md](../README.md) explains local setup and packaging.
- [ ] [docs/setup_walkthrough.md](setup_walkthrough.md) has end-to-end steps.
- [ ] [docs/devops_mcp_bridge.md](devops_mcp_bridge.md) documents the MCP bridge.

## Microsoft 365 App Package

- [ ] `appPackage/manifest.json` uses the correct public domain.
- [ ] `appPackage/projectifai-plugin.json` points to `<host>/openapi.yaml`.
- [ ] `appPackage/openapi.yaml` lists `/scan`, `/plan`, and `/devops/sync`.
- [ ] App icons exist: `color.png` and `outline.png`.
- [ ] `scripts/package_m365_app.ps1` builds `dist/projectifAI-m365-appPackage.zip`.

## Runtime

- [ ] Local action host starts with `scripts/run_local_action_host.ps1`.
- [ ] `scripts/smoke_test_local.ps1` returns health and work-item counts.
- [ ] Foundry knowledge-base variables are configured server-side.
- [ ] DevOps MCP bridge URL is configured server-side if sync is enabled.
- [ ] DevOps sync remains dry-run until explicitly approved.

## Demo Prompts

- "Analyze this project document and create an Azure DevOps work breakdown."
- "Match people to the generated tasks based on skills."
- "Preview the Azure DevOps sync payload before creating work items."
