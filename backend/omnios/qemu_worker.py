"""Detached per-VM QMP owner. Only an ACPI power-button event is accepted."""
import json
import ctypes
import os
import subprocess
import sys
import threading
import time

import psutil

from .vm_drivers import HIDDEN, Qemu, child_environment, spec
from .vm_store import read_json, record, save_json


def supervise(env_id):
    env = record(env_id)
    if env["engine"] != "qemu":
        raise ValueError("This worker requires a QEMU environment.")
    if os.name == "nt" and getattr(sys, "frozen", False):
        # The worker is dedicated to launching external binaries. Give QEMU
        # its normal Windows DLL search path instead of PyInstaller's bundle.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    args = Qemu().command(env)
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=sys.stderr, creationflags=HIDDEN, env=child_environment())
    request = spec(env, "powerdown.json")
    try:
        identity = {"pid": proc.pid, "created": psutil.Process(proc.pid).create_time()}
        current = {}
        def receive():
            for line in proc.stdout:
                message = json.loads(line)
                if message.get("id") == "query-status" and "return" in message:
                    current["status"] = message["return"]["status"]
        reader = threading.Thread(target=receive, daemon=True)
        reader.start()
        # QMP commands are fixed here. No frontend string is interpreted as a monitor command.
        def send(command):
            proc.stdin.write((json.dumps({"execute": command, "id": command}) + "\n").encode("ascii"))
            proc.stdin.flush()
        send("qmp_capabilities")
        observed = None
        last_query = 0.0
        while proc.poll() is None:
            if time.monotonic() - last_query >= 0.8:
                send("query-status")
                last_query = time.monotonic()
            status = current.get("status")
            if status and status != observed:
                save_json(spec(env, "runtime.json"), {**identity, "status": status})
                observed = status
            if request.exists():
                event = read_json(request)
                request.unlink(missing_ok=True)
                if event == identity:
                    send("system_powerdown")
            time.sleep(0.2)
        return proc.returncode
    finally:
        if proc.poll() is None:
            # A controller initialization failure must not strand an unmanaged guest.
            proc.terminate()
            proc.wait(timeout=15)
        proc.stdin.close()
        proc.stdout.close()


if __name__ == "__main__":
    raise SystemExit(supervise(sys.argv[1]))
