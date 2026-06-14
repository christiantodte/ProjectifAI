# Microsoft 365 App Package

This folder contains the files that are zipped and sideloaded into Microsoft
365 Copilot.

- `manifest.json`: Microsoft Teams/Microsoft 365 app manifest.
- `declarativeAgent.json`: Copilot declarative agent definition.
- `projectifai-plugin.json`: OpenAPI plugin manifest.
- `openapi.yaml`: Action API contract.
- `color.png` and `outline.png`: App icons.

Before packaging, replace the placeholder action-host URL:

```powershell
.\scripts\set_app_host.ps1 -BaseUrl "https://<your-public-action-host>"
```

Then build:

```powershell
.\scripts\package_m365_app.ps1
```
