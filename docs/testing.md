# Testing a project inside Linux guests

Finish the Linux installation on each VM's virtual disk and start the installed system. Open its console. Create a regular guest login for running tests and connect the guest to its NAT network.

## Prepare the guest

On Ubuntu, install the tools from the guest console with an administrative account.

```sh
sudo apt update
sudo apt install openssh-server git python3-venv python3-pytest nodejs npm
sudo systemctl enable --now ssh
```

On Alpine, use an installed system with the standard main and community repositories enabled. Run the following as the guest administrator.

```sh
apk add openssh openssh-sftp-server git coreutils python3 py3-pip py3-pytest nodejs npm
rc-update add sshd
rc-service sshd start
```

1. On the host, create a dedicated key using `ssh-keygen -t ed25519 -f ~/.ssh/omnios_runner`. A passphrase-protected key can be loaded with `ssh-add ~/.ssh/omnios_runner` when an SSH agent is running.
2. In the guest, log into the regular test account. Create `~/.ssh` with mode `700`, append the host's **public** key line to `~/.ssh/authorized_keys`, and give the file mode `600`. The guest account must own both.
3. Inside the VM console, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256`. Copy the `SHA256:…` field. OmniOS checks this identity before it authenticates. A reinstall or host-key rotation requires checking the new fingerprint in the console.
4. Open **Cross-Platform Testing → New test run**. Select the running guests, enter each guest username and fingerprint, and specify the host-side SSH key path. Select the `.pub` file for a key loaded into the host's SSH agent or the private file for a dedicated unencrypted key. Keep private keys on the host.

## Choose the source and runner

For a local project, enter an absolute project directory (for example `C:\work\calculator`). OmniOS transfers one frozen copy to all selected guests. The upload limit is 64 MiB and 4,096 files. Dependency trees, Git metadata, symbolic links, virtual environments, common credential files and the selected SSH credentials are excluded. Review the directory for other sensitive files before uploading it to a guest. For a Git project, enter a public HTTPS clone URL. Each guest needs Git, CA certificates and network access. Subsequent guests fetch the exact commit resolved by the first successful checkout. Git submodules and authenticated remotes require preparing a local checkout.

| Runner | Guest command | Example input, one argument per line |
| --- | --- | --- |
| Python | `python3 -m pytest -q` | `tests/test_paths.py` |
| Node.js | `npm test --` | An option supported by the project's test script |
| CLI | Project-relative native executable | First line `bin/check`, second line `--version` |
| Shell script | POSIX `sh` and a project-relative script | First line `scripts/verify.sh`, second line `sample.txt` |

Use **Install project dependencies** for Python or Node projects that need a fresh environment. Python creates a per-run virtual environment, installs pytest and consumes a root-level `requirements.txt` when present. Node runs `npm ci` with the project's lockfile. Each setup has a five-minute deadline and requires guest network access. Projects with other setup steps can supply a trusted shell script. Enter literal argument values in the UI. Pipelines and redirections belong inside the project's script.

The guest test account runs the selected project with its normal permissions. The worker drains combined stdout and stderr, retains the latest 64 KiB per target and records each exit code, elapsed time and recognized failure names. Durations include source preparation and dependency installation. Read the full output in the run detail or export a Markdown report. History and logs stay in `testing.sqlite3` in the OmniOS data directory. The history view shows the 50 most recent runs. A run interrupted by backend termination is marked interrupted on the next history read.

## Understand errors

**AI Assistant** accepts pasted text or a saved run. **Quick checks** identifies known signatures and offers targeted tests immediately.

Choose **Local AI** and select **Download model** once on Windows or Linux x64. OmniOS verifies the SHA-256 of the [Qwen2.5 1.5B Instruct model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and the [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13865). The download is about 1.15 GB. Keep OmniOS open during setup. After setup, analysis needs about 2 GB of available memory and runs offline without an API key. It uses the last 6,000 characters of the redacted input. Review the proposed causes and tests against the original evidence.

**Cloud AI** sends the selected log excerpt and environment outcomes to OpenAI. To enable it, set `OMNIOS_LLM_API_KEY` in the backend process environment before starting OmniOS. Set `OMNIOS_LLM_MODEL` to override the default `gpt-4o-mini` with a chat model supporting strict JSON Schema output. Review logs for confidential data before enabling it. [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Verify real guest execution

On a Linux development host with Docker, an OpenSSH client and the backend development dependencies, run from the repository root

```sh
bash scripts/check-guest.sh
```

The script builds a disposable Debian SSH container with Python and Node, binds its dynamically assigned port to loopback, and reads the host key through the Docker control plane. Four cases exercise the HTTP endpoints, project upload, SSH identity validation, exit codes, captured logs and report export. The script removes its temporary container, fixture image and keys on exit. Docker is a test dependency for this check.

To run those cases on a real test VM, configure a disposable Linux guest with pytest, Node.js, npm, tar, OpenSSH with SFTP and the `timeout` utility. Set `OMNIOS_TEST_GUEST_PORT`, `OMNIOS_TEST_GUEST_USER`, `OMNIOS_TEST_GUEST_KEY` and `OMNIOS_TEST_GUEST_FINGERPRINT` in the host environment. Use the environment's loopback SSH forwarding port and the fingerprint read in its console. Then run with `PYTHONPATH=backend` in the activated backend environment.

```sh
python -m pytest -q backend/tests/test_guest_live.py
```

For an OmniOS-managed fixture, also set `OMNIOS_DATA_DIR` to its isolated library and `OMNIOS_TEST_ENVIRONMENT_ID` to its managed environment ID. This routes the check through the full authenticated API and the real engine's environment lookup. It records four test reports in that fixture's history. All four presets were checked this way inside Alpine Linux 3.23.8 on a Windows x64 host using VirtualBox 7.2.8.
