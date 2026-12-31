# Architecture and scope

```mermaid
flowchart LR
    UI[React workspace] -->|private session on loopback| API[FastAPI]
    Tauri[Tauri desktop process] -->|start and supervise| API
    API --> Engine[VM adapter layer]
    Engine --> QEMU[QEMU + qcow2]
    Engine --> VBox[VirtualBox]
    API --> Host[psutil host samples]
    API --> Runner[Test orchestrator]
    API --> Websites[Website checks]
    Websites --> Edge[Local Windows Edge]
    Websites --> Actions[GitHub Actions]
    Actions --> Chrome[Ubuntu Chrome]
    Actions --> WebKit[macOS WebKit]
    Runner -->|pinned SSH on loopback| VM[Linux guests]
    API --> Assistant[Log analysis]
    Assistant -->|offline inference| Local[Qwen2.5 via llama.cpp]
    Assistant -->|explicit cloud analysis| LLM[LLM API]
```

The UI talks to a single local application service. VM metadata, test history and virtual disks belong to the current OS user. Engine adapters handle platform-specific commands and query engine state before reporting a guest as running. Guests have independent virtual disks. Switching sessions opens the guest's console and leaves the host OS running.

The first supported guest family is x86-64 Linux. Windows hosts can use QEMU with the Windows Hypervisor Platform when available. Software emulation can be slower. Firmware settings and Windows features must be configured by the machine owner. [QEMU Windows accelerator documentation](https://www.qemu.org/docs/master/system/whpx.html)

The guest runner transports source into a selected guest and executes a chosen test there. The host service treats project files and test output as untrusted data. Offline diagnostics work locally. Cloud analysis uses a server-side credential and requires the user's explicit selection.

The desktop launcher owns its local API process. Browser development uses an authenticated same-origin proxy. Build tooling bundles the Python service as a separate executable with Tauri. [Tauri sidecar packaging](https://v2.tauri.app/develop/sidecar/)

## Design decisions

The website runner uses a fresh headless browser per check. On Windows, the packaged service launches an isolated worker with its own temporary output directory. For remote runs, the backend invokes GitHub CLI using the signed-in user's credentials. It sends only the requested page settings and an opaque run ID to the public workflow. The workflow uses the same Python runner on Ubuntu and macOS.

The desktop checks the workflow identity, run ID, platform and archive size before saving the results. It reads the JSON and PNG files in memory without extracting remote paths. Each target's evidence and its screenshot are saved together in SQLite. The application can recover a dispatched workflow when restarted. Website testing and SSH project runs have independent histories and share the dashboard activity list.

| Decision | Reason |
| --- | --- |
| Separate desktop, HTTP and VM processes | The UI can reconnect to a managed guest after a window closes. QEMU has a per-VM monitor worker. VirtualBox owns its native VM process. |
| Keep the engine behind the Python API | The React forms send the same allocation and lifecycle requests for either engine. The adapter translates each operation to its native equivalent. |
| Store image and VM metadata on disk | An ISO's verified SHA-256 identifies its library entry. Atomic metadata writes, an instance lock and native process identity checks protect lifecycle operations across restarts. |
| Store test history in SQLite | Run state and bounded logs survive the desktop session. An interrupted owner is detected on the next history read. |
| Use offline snapshots | Capturing and restoring a stopped guest avoids changing an active filesystem behind the engine's back. Snapshots depend on their parent virtual disk. |
| Keep hard resource checks in the service | Both UI submissions and direct API calls go through the same allocation checks. The service recalculates host budgets when a guest starts. |
| Pin SSH host identities | Guest test execution uses a dedicated account, loopback forwarding, and the fingerprint checked inside the VM console. Project code and install hooks run in the selected guest. |
| Provide quick checks, offline inference and opt-in cloud diagnostics | Quick checks use log patterns. Local AI validates the model and CPU runtime before inference and keeps the analysis on the host. Cloud AI sends a bounded excerpt only when selected. The service masks common credential patterns and validates both model responses. |

## Supported boundaries

The MVP supports local Linux guests, locally readable projects, public HTTPS repositories and guest test runtimes installed by the user. The desktop package targets Windows x64. User-session storage and loopback authentication assume a trusted host account. Capacity planning for a shared host, remote multi-user scheduling, tamper-resistant audit logs and enterprise credential management would require a different deployment boundary.
