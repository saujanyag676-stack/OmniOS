# Local API

The desktop launcher starts the Python service on an OS-assigned IPv4 loopback port. Each launch creates a fresh bearer credential. React retrieves it through the workspace's Tauri command. The development proxy attaches its own credential on the server side and accepts local requests with the workspace client header. All API routes, including reads and the schema, require authentication.

To save the current API specification from the running development workspace, use this PowerShell command. The schema includes the concrete request models, allowed enum values and validation constraints.

```powershell
Invoke-WebRequest -Uri http://127.0.0.1:5173/api/openapi.json -Headers @{'X-OmniOS-Client'='workspace'} -OutFile "$env:TEMP\omnios-openapi.json"
```

| Route under `/api` | Purpose |
| --- | --- |
| `GET /health`, `GET /host` | Service version, host metrics, engine availability and allocation limits |
| `GET /telemetry` | Up to five minutes of real CPU and memory samples and recent failed operations |
| `GET /images`, `GET /images/catalog` | Verified local installers and official download catalog |
| `POST /images/bundled` | Verify and import an installer included in the Windows package by catalog ID |
| `POST /images/import`, `POST /images/download`, `GET /images/download/{id}` | Validate a local ISO or start and monitor a catalog download |
| `GET /environments`, `POST /environments` | List guests or create a virtual disk and engine configuration |
| `POST /environments/{id}/{action}` | Start, stop, restart, open the console or change installer attachment |
| `DELETE /environments/{id}` | Remove a stopped guest and its managed storage |
| `GET /snapshots`, `POST /environments/{id}/snapshots` | List snapshots and capture a stopped guest's disk state |
| `POST /environments/{id}/snapshots/{snapshot_id}/restore`, `DELETE /environments/{id}/snapshots/{snapshot_id}` | Restore or remove a named snapshot |
| `POST /runs`, `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/report` | Submit guest tests, read status and logs, export a Markdown report |
| `GET /assistant/status`, `POST /assistant/model`, `POST /assistant/analyze` | Read provider and download status, start the one-time local model download or analyze a run or log |
| `GET /web/settings` | Check the local Windows target, CLI availability and default repository |
| `POST /web/runs`, `GET /web/runs` | Start or list website comparisons |
| `GET /web/runs/{id}` | Per-platform status, browser, response, duration, failures, logs and `report_ready` |
| `GET /web/runs/{id}/{target}/screen` | Retrieve the target's PNG |
| `GET /web/runs/{id}/report` | Download the completed ZIP report and screenshots. HTTP 409 indicates that the report is incomplete. |

Jobs expose a queued, running or terminal result. Guest command failures appear in test records with their exit codes. HTTP errors indicate problems submitting or handling a request. Stop requests send a graceful guest power event. Refresh environment status to observe shutdown completion.
