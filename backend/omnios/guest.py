"""Prepare a project and execute an explicit test command inside a pinned SSH guest."""

from __future__ import annotations

import os
import re
import shlex
import stat
import tarfile
import threading
import time
import uuid
from contextlib import ExitStack, closing
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Literal
from urllib.parse import urlsplit

import paramiko
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_LOG = 64 * 1024
MAX_SOURCE = 64 * 1024 * 1024
MAX_FILES = 4096
IGNORED = {
    ".git", ".hg", ".svn", ".ssh", ".aws", ".azure", ".gnupg", ".kube",
    ".npmrc", ".pypirc", ".netrc", "_netrc", "node_modules", "__pycache__",
    ".venv", "venv", ".pytest_cache", ".mypy_cache", ".tox", ".DS_Store",
    "target", ".next", ".codex", ".omnios-dev", "id_rsa", "id_dsa", "id_ed25519", "id_ecdsa",
}


class GuestTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment_id: str = Field(min_length=1, max_length=80)
    username: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_.-]{0,31}$")
    key_path: str = Field(min_length=1, max_length=2048)
    host_fingerprint: str = Field(pattern=r"^SHA256:[A-Za-z0-9+/]{43}$")


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_type: Literal["local", "git"]
    source: str = Field(min_length=1, max_length=2048)
    preset: Literal["python", "node", "cli", "script"]
    arguments: list[str] = Field(default_factory=list, max_length=40)
    targets: list[GuestTarget] = Field(min_length=1, max_length=8)
    timeout_seconds: int = Field(default=180, ge=5, le=1800)
    install_dependencies: bool = False

    @model_validator(mode="after")
    def validate_parameters(self):
        if len({t.environment_id for t in self.targets}) != len(self.targets):
            raise ValueError("Choose each environment once.")
        if any(len(arg) > 1024 or any(ord(c) < 32 for c in arg) for arg in self.arguments):
            raise ValueError("Arguments must be single-line strings up to 1024 characters.")
        if self.preset in ("cli", "script"):
            if self.install_dependencies:
                raise ValueError("Automatic dependency installation is available for Python and Node projects.")
            if not self.arguments:
                raise ValueError("Provide the project-relative program or script as the first argument.")
            entry = PurePosixPath(self.arguments[0])
            if (not entry.parts or entry.is_absolute() or ".." in entry.parts
                    or not re.fullmatch(r"[\w ./-]+", self.arguments[0])):
                raise ValueError("Specify a program or script inside the project directory.")
        if self.source_type == "git":
            url = urlsplit(self.source)
            if (url.scheme != "https" or not url.hostname or url.username is not None
                    or url.password is not None or url.query or url.fragment or not url.path.strip("/")
                    or any(c.isspace() or ord(c) < 32 or c == "\\" for c in self.source)):
                raise ValueError("Provide an HTTPS repository URL without embedded credentials or query parameters.")
        return self


def host_path(raw: str) -> Path:
    if raw.startswith(("//", "\\\\")) or "\x00" in raw:
        raise ValueError("Choose an absolute local path.")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ValueError("Choose an absolute local path.")
    return path.resolve(strict=True)


def build_archive(source: Path, output: Path, key_paths: set[Path]) -> None:
    if source == Path(source.anchor) or source == Path.home():
        raise ValueError("Select a project directory, not a drive or home directory.")
    count = size = 0
    excluded_files = key_paths | {output.resolve()} | {k.with_suffix("") for k in key_paths if k.suffix == ".pub"}
    with tarfile.open(output, "w:gz", compresslevel=1) as archive:
        for directory, dirs, files in os.walk(source, followlinks=False):
            base = Path(directory)
            dirs[:] = [d for d in dirs if d not in IGNORED and not d.startswith((".env", ".omnios-live-"))
                       and not _link(base / d)]
            for name in files:
                item = base / name
                if (name in IGNORED or name.startswith(".env") or item.suffix.lower() in
                        {".pem", ".key", ".pfx", ".p12", ".ppk"} or _link(item)):
                    continue
                if not stat.S_ISREG(item.lstat().st_mode) or item.resolve() in excluded_files:
                    continue
                count += 1
                size += item.stat().st_size
                if size > MAX_SOURCE or count > MAX_FILES:
                    raise ValueError("Project exceeds the upload limit of 64 MiB or 4,096 files.")
                archive.add(item, arcname=item.relative_to(source).as_posix(), recursive=False)
    if not count:
        raise ValueError("No project files were found after excluding dependencies, links and local credentials.")


def _link(path: Path) -> bool:
    attrs = getattr(path.lstat(), "st_file_attributes", 0)
    return path.is_symlink() or bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class PinnedHost(paramiko.MissingHostKeyPolicy):
    def __init__(self, fingerprint: str):
        self.fingerprint = fingerprint

    def missing_host_key(self, client, hostname, key):
        if key.get_name() != "ssh-ed25519" or key.fingerprint != self.fingerprint:
            raise ValueError("Guest identity mismatch. Verify the ED25519 fingerprint inside the VM console.")


def _transport(sock, **kwargs):
    transport = paramiko.Transport(sock, **kwargs)
    transport.get_security_options().key_types = ("ssh-ed25519",)
    return transport


def _command(request: RunRequest) -> list[str]:
    if request.preset == "python":
        interpreter = "../venv/bin/python" if request.install_dependencies else "python3"
        return [interpreter, "-m", "pytest", "-q", *request.arguments]
    if request.preset == "node":
        return ["npm", "test", "--", *request.arguments]
    entry, *args = request.arguments
    path = "./" + str(PurePosixPath(entry))
    return ["sh", path, *args] if request.preset == "script" else [path, *args]


@dataclass
class CommandResult:
    code: int
    log: str
    revision: str | None = None


def _execute(client, command: str, limit: int, progress: Callable[[str], None]) -> CommandResult:
    """Continuously drain output even when truncating it to keep SSH flow control moving."""
    deadline = time.monotonic() + limit
    data = bytearray()
    truncated = False
    last_update = time.monotonic()

    def decoded():
        prefix = "[Earlier output truncated]\n" if truncated else ""
        return prefix + data.decode("utf-8", errors="replace")

    with client.get_transport().open_session(timeout=10) as channel:
        channel.settimeout(10)
        channel.set_combine_stderr(True)
        channel.exec_command(command)
        channel.shutdown_write()
        while True:
            if time.monotonic() >= deadline:
                progress(decoded())
                raise TimeoutError("The guest exceeded its execution deadline.")
            if channel.recv_ready():
                data.extend(channel.recv(32768))
                if len(data) > MAX_LOG:
                    del data[:-MAX_LOG]
                    truncated = True
            elif channel.exit_status_ready():
                return CommandResult(channel.recv_exit_status(), decoded())
            else:
                time.sleep(0.05)
            if time.monotonic() - last_update > 0.8:
                progress(decoded())
                last_update = time.monotonic()


def run_in_guest(request: RunRequest, target: GuestTarget, env: dict, archive: Path | None,
                 progress: Callable[[str], None], revision: str | None = None) -> CommandResult:
    if env["status"] != "running":
        raise ValueError("Start this environment before running tests.")
    # Generated internally so cleanup and chdir can target only this private directory.
    work = "/tmp/omnios-" + uuid.uuid4().hex
    with ExitStack() as stack:
        client = stack.enter_context(paramiko.SSHClient())
        client.set_missing_host_key_policy(PinnedHost(target.host_fingerprint))
        key_path = host_path(target.key_path)
        credentials = {"key_filename": str(key_path)}
        if key_path.suffix.lower() == ".pub":
            fields = key_path.read_text(encoding="utf-8").split()
            agent = stack.enter_context(closing(paramiko.Agent()))
            loaded = next((key for key in agent.get_keys()
                           if len(fields) >= 2 and key.get_base64() == fields[1]), None)
            if not loaded:
                raise ValueError("Load this public key's matching private key into your local SSH agent, then retry.")
            credentials = {"pkey": loaded}
        client.connect("127.0.0.1", port=int(env["ssh_port"]), username=target.username,
                       allow_agent=False, look_for_keys=False, timeout=10, banner_timeout=10, auth_timeout=10,
                       channel_timeout=15, transport_factory=_transport, **credentials)
        # A disconnected guest can stop acknowledging SSH channel requests before a read timeout applies.
        # Closing the transport provides a hard outer limit for those waits too.
        total_deadline = request.timeout_seconds + 300 + (320 if request.install_dependencies else 0)
        watchdog = threading.Timer(total_deadline, client.close)
        watchdog.daemon = True
        watchdog.start()
        stack.callback(watchdog.cancel)
        created = _execute(client, f"umask 077 && mkdir {work}", 10, lambda _: None)
        if created.code:
            raise RuntimeError("Could not create a private workspace inside the guest.")
        try:
            if archive:
                with client.open_sftp() as sftp:
                    sftp.get_channel().settimeout(15)
                    deadline = time.monotonic() + 120
                    def check_deadline(sent, total):
                        if time.monotonic() > deadline:
                            raise TimeoutError("Project upload timed out.")
                    sftp.put(str(archive), work + "/source.tgz", callback=check_deadline)
                setup = f"mkdir {work}/project && timeout 60 tar -xzf {work}/source.tgz -C {work}/project"
            else:
                git = ["git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                       "-c", "credential.helper="]
                if revision is None:
                    args = [*git, "clone", "--depth=1", "--", request.source, work + "/project"]
                    setup = "GIT_TERMINAL_PROMPT=0 timeout 120 " + shlex.join(args)
                else:
                    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
                        raise ValueError("Invalid repository revision.")
                    fetch = [*git, "-C", work + "/project", "fetch", "--depth=1", "--", request.source, revision]
                    setup = (f"git init -q {work}/project && GIT_TERMINAL_PROMPT=0 timeout 120 "
                             + shlex.join(fetch) + f" && git -C {work}/project checkout -q --detach FETCH_HEAD")
            prepared = _execute(client, setup, 130, progress)
            if prepared.code:
                return CommandResult(prepared.code, "Source preparation failed.\n" + prepared.log)
            if request.source_type == "git":
                checked_out = _execute(client, f"git -C {work}/project rev-parse --verify HEAD", 10, progress)
                actual = checked_out.log.strip()
                if checked_out.code or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", actual):
                    raise ValueError("Could not confirm the checked-out Git commit.")
                if revision and actual != revision:
                    raise ValueError("Git returned a different commit from the first environment.")
                revision = actual
            if request.install_dependencies:
                # Constant scripts. Repository contents and package hooks execute only inside the guest.
                prepare = ("python3 -m venv ../venv && ../venv/bin/pip install pytest && "
                           "if test -f requirements.txt; then ../venv/bin/pip install -r requirements.txt; fi"
                           if request.preset == "python" else "npm ci --no-audit --no-fund")
                dependencies = _execute(client, f"cd {work}/project && timeout -k 5 300 sh -c " + shlex.quote(prepare),
                                        315, progress)
                if dependencies.code:
                    return CommandResult(dependencies.code, "Dependency installation failed.\n" + dependencies.log, revision)
            command = ["timeout", "-k", "5", str(request.timeout_seconds), *_command(request)]
            entry_setup = ""
            if archive and request.preset == "cli" and os.name == "nt":
                # Windows archives do not carry POSIX executable bits. Enable only the chosen guest copy.
                entry_setup = shlex.join(["chmod", "u+x", "--", _command(request)[0]]) + " && "
            result = _execute(client, f"cd {work}/project && " + entry_setup + shlex.join(command),
                              request.timeout_seconds + 15, progress)
            result.revision = revision
            return result
        finally:
            try:
                _execute(client, f"rm -rf -- {work}", 10, lambda _: None)
            except (OSError, paramiko.SSHException, EOFError):
                pass  # The VM may have stopped. The per-run workspace resides in /tmp.
