# OmniOS

**Compare a website across three platforms, run Linux guests and investigate errors from a Windows PC.**

[Download OmniOS 0.2.2 for Windows x64](https://github.com/saujanyag676-stack/OmniOS/releases/download/v0.2.2/OmniOS-0.2.2-Windows-x64-setup.exe) · [Download page](https://saujanyag676-stack.github.io/OmniOS/) · [Release notes](https://github.com/saujanyag676-stack/OmniOS/releases/tag/v0.2.2) · [SHA-256](https://github.com/saujanyag676-stack/OmniOS/releases/download/v0.2.2/SHA256SUMS.txt)

A developer with one operating system can miss browser-specific layout errors and environment-dependent failures. OmniOS brings together two workflows. Website Testing compares a page in local and remote browsers. Cross-Platform Testing runs a project in prepared Linux VMs over SSH. Both appear in the same desktop workspace.

[Watch the 58-second walkthrough](https://saujanyag676-stack.github.io/OmniOS/demo/) · [View the three-platform workflow](https://github.com/saujanyag676-stack/OmniOS/actions/runs/52975128616)

![OmniOS dashboard with live host metrics, two Alpine environments and a saved website test](docs/showcase/dashboard.png)

## Install on Windows

1. Stop active guests and close OmniOS before upgrading. Download the Windows x64 installer from the release above.
2. Compare its digest with the release checksum using PowerShell.

   ```powershell
   Get-FileHash -Algorithm SHA256 .\OmniOS-0.2.2-Windows-x64-setup.exe
   ```

3. Run the matching EXE and open OmniOS. The installer is unsigned, so Windows may show a reputation warning. It installs for the current user. The default data directory is `%LOCALAPPDATA%\OmniOS`.

| Component | Requirement |
| --- | --- |
| Desktop | Windows x64 with WebView2. Tested on Windows 11 x64. |
| Website checks | Microsoft Edge for local tests. GitHub CLI, network access and a writable public repository with the OmniOS workflow for remote tests. |
| Linux VMs | Disk and RAM for the guest. QEMU 11.2.0 and Alpine Linux 3.23.8 are included. VirtualBox 7.x requires separate installation and drivers. |
| Local AI | About 1.15 GB for a one-time download. The service checks for 2 GiB of available memory before inference. |
| Guest project tests | Installed x86-64 Linux, OpenSSH with SFTP, a test account, a verified host fingerprint and the selected runtime. |

## Test a website

Open **Website Testing**, enter a URL and choose a viewport. Windows Edge can check localhost. For Ubuntu Chrome and macOS WebKit, sign in with GitHub CLI and use a public fork with Actions enabled. Use a public HTTPS page you have permission to test. Remote inputs, screenshots and logs can be public.

The page check records HTTP status, expected text, page exceptions, horizontal overflow and a screenshot. The duration includes browser startup and capture. **Export report** becomes available once every selected target finishes, GitHub confirms completion when applicable and the promised screenshots are saved. The ZIP contains JSON and PNG files.

![Saved comparison of the OmniOS landing page using Edge, Chrome and WebKit](docs/showcase/website-testing.png)

[Website testing guide](docs/websites.md) · [Run and export logic](backend/omnios/websites.py)

## Run a Linux VM

Choose **Create Environment → Start Alpine Linux** for a live guest. For a custom allocation, select **Use included image** or import an x86-64 Linux ISO with its publisher's SHA-256. Install Linux on the guest disk to retain changes. After shutdown, eject the installer and boot from disk.

Snapshots require a stopped VM. The guest must handle an ACPI power event for shutdown or restart. In Alpine, start the power service as root with `rc-service acpid start` for the current session.

![The environment library with a stopped Alpine guest and a running Alpine guest](docs/showcase/environments.png)

[VM setup](docs/virtualization.md) · [Create Environment](docs/showcase/create-environment.png) · [Guest console](docs/showcase/guest-console.png) · [Snapshots](docs/showcase/snapshots.png) · [Resource Monitor](docs/showcase/resource-monitor.png) · [Component notices](docs/third-party.md)

## Test a project

Configure a regular SSH account on an installed guest. In **Cross-Platform Testing**, select a local directory or public HTTPS repository, the test runner and one or more guests. Verify the SSH host-key fingerprint in the guest console. The service runs Python, Node.js, CLI or shell tests in the guest and exports a Markdown report with exit codes and logs.

[Project testing and SSH setup](docs/testing.md) · [Test configuration screenshot](docs/showcase/cross-platform-testing.png)

## Analyze an error

**Quick checks** matches common failure signatures. For a model diagnosis, choose **AI Assistant → Local AI → Download model**. After setup, Qwen2.5 1.5B Instruct runs on your CPU via llama.cpp. Paste a log or choose a saved test run. The local model needs no API key. Verify suggested causes against your environment.

**Cloud AI** is optional. It sends selected excerpts to OpenAI when explicitly chosen and requires `OMNIOS_LLM_API_KEY`. Review inputs before sending them.

![Local AI suggests checking PyYAML after a missing yaml module error](docs/showcase/ai-diagnostics.png)

## Architecture and technology

![Tauri desktop, private FastAPI service, VM adapters, guest tests, browser checks and local model](docs/showcase/architecture-diagram.png)

| Layer | Technology and responsibility |
| --- | --- |
| Desktop | Tauri and Rust supervise a Python sidecar. React and TypeScript render the UI, with Vite for development. |
| Local API | FastAPI and Uvicorn on an assigned loopback port. A fresh session token authenticates each launch. |
| Runtime | QEMU, VirtualBox, psutil, local metadata and SQLite histories. |
| Testing | Playwright, GitHub CLI and Actions for websites. Paramiko over pinned SSH for project tests. |
| Diagnosis | Pattern matching, local llama.cpp inference and optional OpenAI structured output. |
| Packaging and checks | PyInstaller, NSIS, pytest and Playwright. |

[Architecture notes](docs/architecture.md) · [Local API reference](docs/api.md)

## Run from source

Use Node.js 22 or later and Python 3.12 or 3.13. Start the development workspace in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd ci
npm.cmd run dev
```

The development server launches the local service and stores data under `.omnios-dev/data`. To use a different library, set `OMNIOS_DATA_DIR` before starting the app. For development VMs, install QEMU or VirtualBox separately. Set `OMNIOS_QEMU_DIR` to the directory containing both QEMU executables for a portable installation.

For a native desktop build, install Rust, C++ build tools, WebView2 and 7-Zip. Set `OMNIOS_7ZIP` to the path of `7z.exe` if it is outside PATH. Run `npm.cmd run desktop:build`. The build verifies the QEMU package and Alpine ISO, then writes the NSIS installer under `src-tauri/target/release/bundle/nsis`. [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/)

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest
npm.cmd run build
npm.cmd run test:e2e
```

The 0.2.2 local release check passed 40 backend tests and eight browser tests. Five opt-in engine and SSH cases require additional infrastructure. The [GitHub workflow](https://github.com/saujanyag676-stack/OmniOS/actions/runs/52990019440) also runs a Linux SSH fixture and verifies the Windows installer payload.

## Current limits and roadmap

- Guests are x86-64 Linux. The browser matrix uses macOS WebKit, a Playwright build. It does not provide a macOS desktop or a Safari session.
- The website probe checks one page at a time. Hosted runners can queue or be cancelled. Public workflow artifacts expire after two days.
- VirtualBox can briefly retain a lock after shutdown. Local AI suggestions need review. Cloud AI depends on provider access.
- Possible next steps include clearer cancellation messages, recovery after transient VM locks, a native completion event and signed Windows distribution. These are proposals.

## Contributions and license

Report a reproducible problem or propose an improvement in [GitHub Issues](https://github.com/saujanyag676-stack/OmniOS/issues). See [Contributing](CONTRIBUTING.md) for development and verification.

The project has no published license yet. Discuss code contributions and reuse with the maintainer first. The [third-party notices](docs/third-party.md) cover bundled components separately.
