"""Host-side adapters. All executables receive argv arrays and private VM paths."""
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psutil
from fastapi import HTTPException

from .vm_store import bucket, bundled_path, read_json, save_json, vm_dir

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SUPPORTED = platform.system() in {"Windows", "Linux"} and platform.machine().lower() in {"amd64", "x86_64"}


QEMU_TOOLS = ("qemu-system-x86_64", "qemu-img")


def qemu_directory():
    """Keep the emulator and disk tool together, even with an incomplete override."""
    override = os.environ.get("OMNIOS_QEMU_DIR")
    suffix = ".exe" if os.name == "nt" else ""
    for directory in (Path(override) if override else None, bundled_path("qemu")):
        if directory and directory.is_absolute() and all(
            (directory / (tool + suffix)).is_file() for tool in QEMU_TOOLS
        ):
            return directory
    return None


def executable(name):
    if name in QEMU_TOOLS:
        directory = qemu_directory()
        if directory:
            return str(directory / (name + (".exe" if os.name == "nt" else "")))
    in_path = shutil.which(name)
    if in_path:
        return in_path
    if os.name == "nt":
        folder = "Oracle/VirtualBox" if name == "VBoxManage" else "qemu"
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / folder / f"{name}.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def child_environment():
    env = os.environ.copy()
    for key in ("OMNIOS_LLM_API_KEY", "OMNIOS_SESSION_TOKEN", "OMNIOS_PARENT_PID", "OMNIOS_PORT", "OPENAI_API_KEY",
                "GH_TOKEN", "GITHUB_TOKEN", "OMNIOS_GITHUB_TOKEN"):
        env.pop(key, None)
    if getattr(sys, "frozen", False) and os.name != "nt":
        if env.get("LD_LIBRARY_PATH_ORIG"):
            env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def run(*args, timeout=45):
    try:
        proc = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=HIDDEN,
                              env=child_environment())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(503, "The virtualization tool failed to respond. Check its installation or try again.") from exc
    if proc.returncode:
        detail = (proc.stderr or proc.stdout).strip()[-1600:]
        raise HTTPException(409, detail or "The virtualization engine rejected the operation.")
    return proc.stdout


def pairs(text):
    result = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            result[key.strip('"')] = value.strip('"')
    return result


def spec(env, field):
    return vm_dir(env["id"]) / field


def native_id(env):
    return str(uuid.UUID(env["id"]))


def image_path(env):
    return bucket("images") / f"{env['image_id']}.iso"


def identity(pid, created):
    try:
        proc = psutil.Process(pid)
        if abs(proc.create_time() - created) < 0.01 and proc.status() != psutil.STATUS_ZOMBIE:
            return proc
    except psutil.NoSuchProcess:
        pass
    return None


def focus(pid, window_name):
    if os.name == "nt" and pid:
        from ctypes import wintypes as wt
        user32 = ctypes.windll.user32
        windows = []
        callback = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        @callback
        def collect(hwnd, _):
            owner = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
                windows.append(hwnd)
            return True
        user32.EnumWindows(collect, 0)
        if windows:
            handle = wt.HWND(windows[0])
            user32.ShowWindow(handle, 9)
            user32.SetForegroundWindow(handle)
            return
    elif os.name != "nt" and shutil.which("wmctrl"):
        run("wmctrl", "-a", window_name)
        return
    raise HTTPException(409, "Select the open VM console in the host task switcher. Automatic focus requires a visible Windows console or wmctrl on X11.")


class Qemu:
    key = "qemu"
    instructions = "Install 64-bit QEMU with qemu-system-x86_64 and qemu-img, or reinstall OmniOS for Windows to restore the bundled engine."

    def installed(self):
        return bool(executable("qemu-system-x86_64") and executable("qemu-img"))

    def bundled(self):
        directory = bundled_path("qemu")
        return directory is not None and directory == qemu_directory()

    def create(self, env):
        run(executable("qemu-img"), "create", "-f", "qcow2", spec(env, "disk.qcow2"), f"{env['disk_gb']}G")

    def process(self, env):
        path = spec(env, "runtime.json")
        if path.exists():
            info = read_json(path)
            proc = identity(info["pid"], info["created"])
            if proc and native_id(env) in proc.cmdline():
                return proc
        return None

    def state(self, env):
        proc = self.process(env)
        if proc:
            status = read_json(spec(env, "runtime.json")).get("status", "running")
            return {"running": "running", "paused": "paused", "suspended": "paused"}.get(status, "busy"), proc.pid
        worker_path = spec(env, "worker.json")
        if worker_path.exists():
            info = read_json(worker_path)
            if identity(info["pid"], info["created"]):
                return "busy", None
        return ("stopped" if spec(env, "disk.qcow2").is_file() else "unavailable"), None

    def command(self, env):
        binary = executable("qemu-system-x86_64")
        accelerators = run(binary, "-accel", "help").split()
        accel = []
        if os.name == "nt" and "whpx" in accelerators:
            accel = ["-accel", "whpx"]
        elif os.name != "nt" and "kvm" in accelerators and os.access("/dev/kvm", os.R_OK | os.W_OK):
            accel = ["-accel", "kvm"]
        disk = str(spec(env, "disk.qcow2")).replace(",", ",,")
        args = [binary, "-name", f"OmniOS {env['name']}", "-uuid", native_id(env), *accel, "-accel", "tcg",
                "-m", str(env["memory_mb"]), "-smp", str(env["cpu"]), "-drive", f"file={disk},if=virtio,format=qcow2",
                "-boot", "order=cd,menu=on", "-nic", f"user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:{env['ssh_port']}-:22",
                "-qmp", "stdio", "-monitor", "none", "-serial", "none"]
        if env["installer_attached"]:
            args.extend(["-cdrom", str(image_path(env)).replace(",", ",,")])
        return args

    def start(self, env):
        # The detached worker holds the QMP stdin pipe while the desktop is closed.
        entry = [sys.executable, "--qemu-worker"] if getattr(sys, "frozen", False) else [sys.executable, "-m", "omnios.qemu_worker"]
        child_env = child_environment()
        if getattr(sys, "frozen", False):
            # A one-file worker must own its unpacked runtime after the API exits.
            child_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        child_env["PYTHONPATH"] = os.pathsep.join([str(Path(__file__).resolve().parents[1]), child_env.get("PYTHONPATH", "")])
        with spec(env, "engine.log").open("wb") as log:
            child = subprocess.Popen([*entry, env["id"]], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     env=child_env, creationflags=HIDDEN, start_new_session=os.name != "nt")
        save_json(spec(env, "worker.json"), {"pid": child.pid, "created": psutil.Process(child.pid).create_time()})
        for _ in range(120):
            if child.poll() is not None:
                message = spec(env, "engine.log").read_text(encoding="utf-8", errors="replace")[-1200:]
                raise HTTPException(409, message.strip() or "QEMU could not start. Check acceleration and display support.")
            proc = self.process(env)
            if proc:
                return
            time.sleep(0.1)
        raise HTTPException(503, "QEMU startup is taking longer than expected. Refresh the environment before retrying.")

    def stop(self, env):
        proc = self.process(env)
        if not proc:
            raise HTTPException(409, "The VM is already stopped.")
        save_json(spec(env, "powerdown.json"), {"pid": proc.pid, "created": proc.create_time()})

    def console(self, env):
        proc = self.process(env)
        if proc:
            focus(proc.pid, f"OmniOS {env['name']}")

    def installer(self, env, attached):
        pass  # The next boot command reads installer_attached.

    def snapshots(self, env):
        info = json.loads(run(executable("qemu-img"), "info", "--output=json", spec(env, "disk.qcow2")))
        return [snap["name"] for snap in info.get("snapshots", [])]

    def snapshot(self, env, action, tag):
        flag = {"create": "-c", "restore": "-a", "delete": "-d"}[action]
        run(executable("qemu-img"), "snapshot", flag, tag, spec(env, "disk.qcow2"), timeout=180)

    def remove(self, env):
        pass  # All QEMU resources live under the application-owned VM directory.


class VirtualBox:
    key = "virtualbox"
    instructions = "Install Oracle VirtualBox 7.x with its Windows host drivers, then reopen OmniOS under your desktop account."

    def installed(self):
        return bool(executable("VBoxManage"))

    def cli(self, *args, timeout=60):
        return run(executable("VBoxManage"), *args, timeout=timeout)

    def info(self, env):
        return pairs(self.cli("showvminfo", native_id(env), "--machinereadable"))

    def state(self, env):
        info = self.info(env)
        state = info.get("VMState", "")
        mapped = {"poweroff": "stopped", "aborted": "stopped", "running": "running", "paused": "paused"}
        pid = int(info.get("SessionPID") or 0) or None
        if not pid and state in ("running", "paused"):
            # Windows hardening launches tiny supervisor processes with the same UUID.
            # The VM process owns the guest working set.
            matches = []
            for proc in psutil.process_iter(["name"], ad_value=None):
                if (proc.info["name"] or "").lower() not in {"virtualboxvm.exe", "vboxheadless.exe", "virtualboxvm", "vboxheadless"}:
                    continue
                try:
                    if native_id(env) in proc.cmdline():
                        matches.append((proc.memory_info().rss, proc.pid))
                except psutil.Error:
                    continue
            pid = max(matches)[1] if matches else None
        return mapped.get(state, "busy"), pid

    def create(self, env):
        uid = native_id(env)
        disk = str(spec(env, "disk.vdi"))
        self.cli("createvm", "--name", f"OmniOS-{env['id'][:12]}", "--uuid", uid, "--ostype", "Linux_64",
                 "--basefolder", vm_dir(env["id"]), "--register")
        self.cli("modifyvm", uid, "--memory", env["memory_mb"], "--cpus", env["cpu"], "--nic1", "nat",
                 "--nat-pf1", f"omnios-ssh,tcp,127.0.0.1,{env['ssh_port']},,22",
                 "--boot1", "disk", "--boot2", "dvd", "--boot3", "none", "--boot4", "none",
                 "--graphicscontroller", "vmsvga", "--vram", "32", "--audio-enabled", "off")
        self.cli("createmedium", "disk", "--filename", disk, "--size", env["disk_gb"] * 1024, "--format", "VDI")
        self.cli("storagectl", uid, "--name", "SATA", "--add", "sata", "--controller", "IntelAhci")
        self.cli("storageattach", uid, "--storagectl", "SATA", "--port", "0", "--device", "0", "--type", "hdd", "--medium", disk)
        self.installer(env, True)

    def start(self, env):
        # After ACPI shutdown, VMState becomes poweroff just before the previous
        # GUI session releases its lock. Retry only that transient engine error.
        for attempt in range(20):
            try:
                self.cli("startvm", native_id(env), "--type", "gui", timeout=90)
                return
            except HTTPException as exc:
                if "already locked by a session" not in str(exc.detail) or attempt == 19:
                    raise
                time.sleep(0.4)

    def stop(self, env):
        self.cli("controlvm", native_id(env), "acpipowerbutton")

    def console(self, env):
        _, pid = self.state(env)
        focus(pid, f"OmniOS-{env['id'][:12]}")

    def installer(self, env, attached):
        self.cli("storageattach", native_id(env), "--storagectl", "SATA", "--port", "1", "--device", "0",
                 "--type", "dvddrive", "--medium", str(image_path(env)) if attached else "emptydrive")

    def snapshots(self, env):
        try:
            values = pairs(self.cli("snapshot", native_id(env), "list", "--machinereadable"))
        except HTTPException as exc:
            if "does not have any snapshots" in str(exc.detail).lower():
                return []
            raise
        return [value for key, value in values.items() if key == "SnapshotName" or key.startswith("SnapshotName-")]

    def snapshot(self, env, action, tag):
        cmd = "take" if action == "create" else action
        self.cli("snapshot", native_id(env), cmd, tag, timeout=180)

    def remove(self, env):
        # Unregister first, without giving the engine permission to recursively unlink
        # external media. The service separately removes the UUID-owned directory.
        try:
            self.cli("unregistervm", native_id(env))
        except HTTPException as exc:
            if "VBOX_E_OBJECT_NOT_FOUND" not in str(exc.detail):
                raise


DRIVERS = {engine.key: engine for engine in (Qemu(), VirtualBox())}
