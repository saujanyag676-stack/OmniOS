# First Linux environment

OmniOS supports x86-64 Linux installer ISOs on x86-64 Windows and Linux hosts. Each environment opens in a native VM window. The host desktop and other running guests remain available in the task switcher.

## Prepare the host

The Windows x64 installer includes QEMU and the Alpine Linux ISO. Select **Create Environment → Start Alpine Linux** to boot the live console. OmniOS verifies the ISO, creates a virtual disk, and starts the guest with the recommended host allocation. A live session uses temporary storage. Follow the installation steps below to keep changes after shutdown.

For customized resources choose **Use included image**. For development builds and other engines, follow these host setup steps.

1. For a development build, install 64-bit QEMU from the distribution linked by the QEMU project. A complete `OMNIOS_QEMU_DIR` override takes precedence over the bundled copy. OmniOS also checks PATH and `C:\Program Files\qemu` for `qemu-system-x86_64` and `qemu-img`. On Windows, WHPX acceleration requires the Windows Hypervisor Platform optional feature and hardware virtualization support. QEMU can fall back to slower TCG software emulation. On Linux, OmniOS uses KVM when the current user can access `/dev/kvm`. [QEMU downloads](https://www.qemu.org/download/) · [WHPX documentation](https://www.qemu.org/docs/master/system/whpx.html)
2. Alternatively, install VirtualBox 7.x with its host drivers. Its local management service must be accessible under the signed-in desktop account. OmniOS detects `VBoxManage` on PATH or in the default Windows installation directory. [VirtualBox downloads](https://www.virtualbox.org/wiki/Downloads)
3. Open **Create Environment**. The host check reports engine availability and currently safe allocation limits. Use a smaller allocation or free host resources if the requested settings exceed the budget.

## Install Linux

1. Use the included Alpine Linux Virtual x86-64 ISO, download it from the catalog, or import an absolute local path to a Linux installer and paste its SHA-256 from the publisher. For an imported distribution with a signed checksum manifest, verify the publisher's signature before entering its digest. The catalog pins the exact official artifact and digest. Downloads require HTTPS, reject redirects, stream into a temporary file, and enter the library after the digest matches. [Official Alpine release directory](https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/x86_64/) · [Ubuntu checksum and signature verification](https://documentation.ubuntu.com/security/software-integrity/image-verification/)
2. Choose a name, engine, CPU count, RAM and disk capacity. OmniOS creates a private dynamically allocated disk and attaches the installer.
3. Start the environment. In Alpine's live console, log in as `root` and run `setup-alpine`. To persist the installation, select the VM's empty disk (normally `vda` for QEMU or `sda` for VirtualBox), choose `sys` disk mode, and complete the installer. Select OpenSSH when prompted if the VM will run tests. [Alpine installation guide](https://docs.alpinelinux.org/user-handbook/0.1a/Installing/setup_alpine.html)
4. Shut down from inside the installer after installation. Eject the installer using the environment controls, then start the VM. The normal boot order tries its virtual disk before the optical drive. The installer can also be reattached while the VM is stopped.
5. Use **Console** to bring the running VM window forward. Windows may highlight its taskbar entry when the foreground-window policy restricts focus. On X11, automatic focus uses `wmctrl`. The native task switcher also works.

OmniOS requests a guest ACPI power-button event for **Stop**. Some live installers require you to finish shutdown in their own console. **Restart** waits for the guest to shut down before starting it again. A stopped service can reconnect to its existing VMs. A small per-VM QEMU worker owns the QMP pipe while the desktop application is closed.

On Alpine, run `rc-service acpid start` as root to enable the guest power button in the current session. On an installed guest, `rc-update add acpid` enables it at future boots.

## Prepare the guest for testing

Install the project's language runtime, test runner, `tar`, `timeout`, and OpenSSH server with its SFTP subsystem. Add Git for repository-based tests. On Alpine, run these administrator commands inside the guest and enable the packages needed by your project.

```sh
apk add openssh openssh-sftp-server git python3 py3-pytest nodejs npm coreutils
rc-update add sshd
rc-service sshd start
```

Create an unprivileged guest account and add a dedicated host SSH public key to that account's `~/.ssh/authorized_keys`. Give the guest account ownership of the directory and file, with permissions 700 and 600 respectively. Keep the private key on the host. Obtain the guest's ED25519 fingerprint in its console.

```sh
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

In **Cross-Platform Testing**, choose the running environment, supply the guest username, the local private-key path and the displayed SHA-256 fingerprint. OmniOS connects using the environment's NAT forward from the host loopback address to guest TCP port 22. Each guest needs its own identity details. Install project dependencies in the guest or use the runner's dependency-install option. The Linux-first release can compare different Linux distributions and runtime configurations.

## Storage and snapshots

QEMU uses qcow2 internal disk snapshots. VirtualBox uses native snapshots and differencing disks. Snapshot creation, restore and deletion require a stopped environment. Restore replaces the guest's current disk state with the captured state. Snapshot history while running reflects the last list observed by OmniOS. A snapshot shares storage with the VM and is lost when its environment is deleted. A full backup requires a separate offline copy of the environment and any required media. [QEMU disk image tools](https://www.qemu.org/docs/master/tools/qemu-img.html) · [VirtualBox snapshot commands](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/vboxmanage.html)

The resource monitor reports host utilization from psutil, allocated guest memory, process working set and process CPU where accessible. Guest process CPU is measured in logical-core equivalents and can exceed 100 percent on a multicore VM. Virtual disk capacity is the configured maximum, while storage consumption reflects the current disk files and differencing images. Snapshots can increase disk consumption beyond the base disk's capacity.

The service reserves at least 1 GiB of currently available host RAM, caps total active guest memory assignments at 80 percent of physical RAM, and keeps spare logical CPUs on multicore hosts. It reserves 5 GiB of free storage in addition to managed unconsumed virtual disk commitments. Budgets are checked at create and start. Additional snapshots, changes outside OmniOS and other applications can use space over time.

By default the Windows library is under `%LOCALAPPDATA%\OmniOS`. Set `OMNIOS_DATA_DIR` before startup to select another local drive. Changes to the library should go through the application. Keep a single copy of each environment's native registration and close its console before removing it. On Mac hardware, macOS guest provisioning is outside this release's supported platform matrix.
