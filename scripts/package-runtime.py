"""Prepare the private x64 runtime for Windows packaging without running a third-party installer."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import httpx

from omnios.vm_images import CATALOG

QEMU_URL = "https://qemu.weilnetz.de/w64/qemu-w64-setup-20261218.exe"
QEMU_SHA512 = (
    "ce9e978ccf715a9cb987c7097ce7e99eb60567af771672eb215895943e89e3e0"
    "fa86dafa21394cd4dcfcb9b3f796515c43daa3dd1bef8983917bcc0466a6d2c8"
)
TOOLS = ("qemu-system-x86_64.exe", "qemu-img.exe")


def verified_download(cache, url, algorithm, expected):
    path = cache / url.rsplit("/", 1)[-1]
    if not path.exists():
        print(f"Downloading {url}", flush=True)
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as partial:
            temp = Path(partial.name)
        try:
            with httpx.stream("GET", url, timeout=90, follow_redirects=False) as response:
                response.raise_for_status()
                with temp.open("wb") as stream:
                    for chunk in response.iter_bytes(1024 * 1024):
                        stream.write(chunk)
            verify(temp, algorithm, expected)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    else:
        verify(path, algorithm, expected)
    return path


def verify(path, algorithm, expected):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, algorithm).hexdigest()
    if digest != expected:
        raise SystemExit(f"Checksum mismatch for {path}. Check the publisher's release before retrying.")


def stage_qemu(archive, destination):
    seven_zip = os.environ.get("OMNIOS_7ZIP") or shutil.which("7z")
    if not seven_zip:
        installed = Path(os.environ["ProgramFiles"]) / "7-Zip" / "7z.exe"
        if not installed.is_file():
            raise SystemExit("Install 7-Zip for the build or set OMNIOS_7ZIP to the full path to 7z.exe.")
        seven_zip = str(installed)
    destination.mkdir(parents=True)
    # QEMU loads some DLLs dynamically. Keep the full DLL set but only the PC tools and firmware.
    subprocess.run([seven_zip, "x", "-y", "-bd", "-bso0", "-o" + str(destination), str(archive),
                    *TOOLS, "*.dll", "COPYING*", "README.rst", "VERSION", "share/bios*.bin",
                    "share/vgabios*.bin", "share/kvmvapic.bin", "share/efi-virtio.rom",
                    "share/pxe-virtio.rom", "share/keymaps/*"], check=True)
    for name in ("COPYING", "COPYING.LIB", "share/bios-256k.bin", "share/vgabios-stdvga.bin"):
        if not (destination / name).is_file():
            raise SystemExit(f"Missing QEMU resource: {name}")
    for tool in TOOLS:
        subprocess.run([str(destination / tool), "--version"], check=True, timeout=20)


def main(work):
    cache = work / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    qemu = verified_download(cache, QEMU_URL, "sha512", QEMU_SHA512)
    image = CATALOG[0]
    iso = verified_download(cache, image["url"], "sha256", image["sha256"])
    runtime = work / "runtime"
    if runtime.is_symlink() or runtime.is_junction():
        raise SystemExit("Refusing to replace a linked runtime directory.")
    if runtime.exists():
        shutil.rmtree(runtime)
    stage_qemu(qemu, runtime / "qemu")
    (runtime / "media").mkdir()
    shutil.copyfile(iso, runtime / "media" / iso.name)
    shutil.copyfile(Path(__file__).parent.parent / "docs" / "third-party.md", runtime / "third-party.md")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
