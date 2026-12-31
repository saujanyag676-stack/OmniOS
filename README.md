# OmniOS

A Windows desktop workspace for comparing websites across platforms, running Linux virtual machines and analyzing errors with local AI.

**[Download OmniOS 0.2.1 for Windows x64](https://github.com/saujanyag676-stack/OmniOS/releases/download/v0.2.1/OmniOS-0.2.1-Windows-x64-setup.exe)** · [SHA-256 checksum](https://github.com/saujanyag676-stack/OmniOS/releases/download/v0.2.1/SHA256SUMS.txt) · [Release notes](https://github.com/saujanyag676-stack/OmniOS/releases/tag/v0.2.1)

## Test a website

Open **Website Testing** and enter a URL. Windows uses local Microsoft Edge, including for localhost. Ubuntu Chrome and macOS WebKit run on standard GitHub Actions runners. For those targets, sign in with GitHub CLI, select a public OmniOS repository you can write to, and confirm public sharing. Compare the screenshots, HTTP responses, run times and browser errors in one report. [Setup and privacy guide](docs/websites.md) · [Verified GitHub run](https://github.com/saujanyag676-stack/OmniOS/actions/runs/52960217675)

![OmniOS comparison of a real website on Windows, Ubuntu and macOS](docs/website-comparison.png)

## Run a Linux VM

The unsigned installer includes QEMU 11.2.0, the Python service and the Alpine Linux 3.23.8 installer. Open OmniOS and select **Create Environment → Start Alpine Linux** to boot a live guest with recommended resources. Choose **Use included image** to customize the VM. [First VM setup](docs/virtualization.md) · [Third-party components](docs/third-party.md)

![OmniOS dashboard showing live Windows host metrics](docs/dashboard.png)

## Run from source

Install Node.js 22 or later and Python 3.12 or 3.13. From PowerShell in the project directory, run these commands and open the local address printed by Vite. If the Python launcher is unavailable, use the path to your Python executable in place of `py -3.13`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd ci
npm.cmd run dev
```

This starts both React and the private Python service. Development data stays in `.omnios-dev/data`. The installed desktop app uses `%LOCALAPPDATA%\OmniOS`. Set `OMNIOS_DATA_DIR` before launch to select a specific library. Use **Settings** to check engine availability and switch themes.

For a portable QEMU installation, set `OMNIOS_QEMU_DIR` to the directory containing `qemu-system-x86_64.exe` and `qemu-img.exe` before launching OmniOS. The original development workspace includes a verified copy at `target/verification/qemu/native` and an Alpine ISO at `target/verification/media`. A fresh checkout requires a separate engine installation.

## Build the Windows installer

For native development, install the Windows Rust toolchain, C++ build tools and WebView2. `npm.cmd run sidecar` packages the Python service into a standalone executable. `npm.cmd run desktop:dev` launches the development desktop window. [Tauri Windows build prerequisites](https://v2.tauri.app/start/prerequisites/)

For the x64 installer, install [7-Zip](https://www.7-zip.org/) or set `OMNIOS_7ZIP` to the absolute path of `7z.exe`. Run `npm.cmd run desktop:build`. The build downloads the pinned QEMU distribution and Alpine ISO into `.omnios-dev/package/downloads`, verifies both hashes and stages the required Windows tools and firmware. It rechecks the cached files on subsequent builds. The installer puts the runtime and ISO alongside the service and removes those files on uninstall. Stop active VMs before upgrading.

The original development workspace includes an alternative LLVM toolchain under `.omnios-dev/toolchain`. For that workspace only, use these PowerShell settings to reproduce the local build.

```powershell
$toolsRoot = (Resolve-Path '.omnios-dev/toolchain').Path
$env:RUSTUP_HOME = Join-Path $toolsRoot 'rustup'
$env:CARGO_HOME = Join-Path $toolsRoot 'cargo'
$env:RUSTUP_TOOLCHAIN = 'stable-x86_64-pc-windows-gnullvm'
$env:PATH = (Join-Path $env:CARGO_HOME 'bin') + ';' + (Join-Path $toolsRoot 'llvm-mingw-20261215-ucrt-x86_64/bin') + ';' + $env:PATH
$env:CARGO_BUILD_JOBS = '6'
$env:OMNIOS_7ZIP = 'C:\Program Files\NVIDIA Corporation\NVIDIA App\7z.exe'
npm.cmd run desktop:build
```

The Windows build writes the installer under `src-tauri/target/release/bundle/nsis`. The 0.1.1 installer payload was extracted into a clean directory and launched with a separate WebView2 profile. **Start Alpine Linux** used the bundled QEMU binary and verified ISO to boot to the Alpine login prompt without a QEMU path override.

## First session

1. Open **Create Environment**. Select the included Alpine Linux installer, download it in development mode or import an x86-64 Linux ISO with its publisher's SHA-256 digest.
2. Choose an available engine, review the recommended CPU, memory and disk allocation, and create the VM. Start it and complete Linux installation inside its console.
3. Shut down the guest, eject the installer, and boot from the virtual disk. Create a named snapshot while the guest is stopped.
4. Configure a guest test account with OpenSSH. In **Cross-Platform Testing**, select a project or HTTPS repository, a runner and the guests. Compare their logged outcomes and export a Markdown report.
5. Open **AI Assistant** with a failed run or pasted log. **Quick checks** works immediately. For offline model analysis, select **Local AI** and download the model once (about 1.15 GB). No API key is needed. **Cloud AI** requires `OMNIOS_LLM_API_KEY` and explicit selection.

| Guide | Contents |
| --- | --- |
| [Virtual machines](docs/virtualization.md) | Host compatibility, Linux installation, console access, shutdown and snapshots |
| [Guest testing and AI](docs/testing.md) | SSH setup, runner arguments, test reports and cloud analysis |
| [Architecture](docs/architecture.md) | Component diagram, process boundary and engineering decisions |
| [Local API](docs/api.md) | Authentication, endpoint groups and live OpenAPI schema |

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest
npm.cmd run build
npm.cmd run test:e2e
```

Playwright uses the installed Microsoft Edge browser on Windows and Chromium on Linux. On Linux, install the browser with `npx playwright install --with-deps chromium`. The browser suite launches its own local service and a temporary data directory. The optional Docker guest fixture and real-VM checks are documented in the guest testing guide.

## Development roadmap

1. Connect a React and TypeScript dashboard to a loopback FastAPI service. Give each Tauri session its own credentials.
2. Detect host resources and virtualization engines. Create Linux VMs from verified installation media and control their real lifecycle.
3. Run repeatable project tests inside selected guests and retain comparable results and logs.
4. Explain failures locally and optionally send selected logs to a structured-output language model.
5. Add engine-backed snapshots, host monitoring, automated checks and a Windows packaging workflow.

## Workspace

```text
frontend/           React, TypeScript, Vite, Tailwind and Playwright
backend/omnios/     FastAPI, VM adapters, resource sampling, test runs and analysis
backend/tests/      API, service and adapter checks
src-tauri/          Desktop lifecycle, private API session and installer configuration
scripts/            Local launch and packaging entry points
docs/               Architecture, guest setup and operating guides
.github/workflows/  Build and test automation
```

## Host preflight

The development host runs Windows 11 x64 on an AMD Ryzen 7 7445HS with 6 physical cores, 12 logical processors and 15.2 GiB of usable RAM. The initial scan found about 106 GiB of free storage, VirtualBox 7.2.8, Node.js 24 and Python 3.13. VirtualBox reported hardware virtualization support and booted an Alpine x86-64 guest. The application measures available memory and disk space again before allocating resources.

## Verified milestones and remaining scope

| Phase | Working milestone | Verification |
| --- | --- | --- |
| 1 | Eight connected workspace views, desktop shell, light and dark themes | TypeScript build and live browser navigation |
| 2 | Verified installer library, recommended allocations, VM lifecycle and native consoles | Booted the catalog Alpine installer with QEMU 11.2.0 and VirtualBox 7.2.8 on this Windows host |
| 3 | Python, Node, CLI and shell-script runners over pinned SSH | Ran all four on Alpine, including a deliberate failure with exit code 17 and a Markdown report |
| 4 | Quick checks, offline Qwen2.5 analysis and optional cloud AI | Verified local model inference in the Windows desktop app. Cloud success and error paths were exercised with test fixtures. |
| 5 | Engine-backed offline snapshots, host and VM metrics, automated verification and packaging | Snapshot creation, restore and deletion with both engines. The packaged service reconnected to a live QEMU guest after service restart. |

The default backend suite passed 40 checks. Five additional opt-in cases require a native engine or prepared SSH guest. The four runner cases were executed against a live VM, and the storage case was executed separately with each engine. All eight Playwright tests passed in Edge, including a localhost website check and report export. The export regression check covers both unfinished targets and delayed workflow confirmation.

The MVP targets x86-64 Linux guests. Guests require a one-time OS installation and SSH setup. Additional guest families, unattended provisioning, signed distribution and authenticated private Git remotes are future work. Live cloud output requires a configured provider account.
