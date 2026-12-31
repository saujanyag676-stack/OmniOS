# Contributing to OmniOS

Start with a [GitHub issue](https://github.com/saujanyag676-stack/OmniOS/issues) describing the behavior you observed or a proposal. The project license is pending. Discuss the scope and contribution terms with the maintainer before submitting code.

## Report a problem

Include OmniOS version, Windows version, engine or browser, exact steps, expected behavior and actual behavior. For website checks, include the public workflow link or a sanitized status summary. For a VM issue, mention the guest, ISO, boot mode and whether ACPI shutdown is configured.

Remove tokens, private URLs, SSH keys, usernames, paths and sensitive logs. Never upload a VM disk or a private project archive.

## Local development

Use Python 3.12 or 3.13, Node.js 22 or later and the dependencies in the repository README. Use a disposable test library and avoid live services unless the test explicitly requires them.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd ci
.\.venv\Scripts\python.exe -m pytest
npm.cmd run build
npm.cmd run test:e2e
```

Run the browser suite with Edge on Windows. For Linux browser tests, install Playwright Chromium. Follow [the integration guide](docs/testing.md) for the SSH fixture.

## Propose a focused change

- Keep one behavior per pull request. Describe the failing case, what changed and how to verify it.
- Add a regression case when the existing tests miss a behavior. Keep provider calls mocked in routine tests.
- Do not commit runtime downloads, test databases, installer binaries, credentials or personal screenshots.
- Verify error handling and cleanup for VM and browser failures. Document changes to accepted inputs or public evidence.

Suggested starting points include distinguishing cancelled runners from browser failures, handling VirtualBox session locks after shutdown and improving the first-run setup for Alpine power management.
