# Windows installer components

## QEMU

OmniOS launches the QEMU emulator and disk utility as separate processes. The Windows installer includes the x86-64 runtime from [Stefan Weil's Windows build of December 18, 2026](https://qemu.weilnetz.de/w64/qemu-w64-setup-20261218.exe). The build identifies itself as `11.2.0 (v11.2.0-12142-g6a538989ad)`. The packaging script checks the [publisher's SHA-512](https://qemu.weilnetz.de/w64/qemu-w64-setup-20261218.sha512) before extracting any files.

Copyright © 2003–2026 Fabrice Bellard and the QEMU Project developers. QEMU is distributed under the GNU General Public License version 2. Individual components may have different terms. The installer includes the upstream `qemu/COPYING`, `qemu/COPYING.LIB` and `qemu/README.rst` files. See the [QEMU license information](https://www.qemu.org/docs/master/about/license.html) and [Windows build information and source links](https://qemu.weilnetz.de/w64/).

The upstream [QEMU source archive for 11.2.0](https://download.qemu.org/qemu-11.2.0.tar.xz), [Windows build source tree](https://repo.or.cz/qemu/ar7.git) and [build scripts](https://github.com/stweil/qemu) are available from their maintainers.

## Alpine Linux

The installer contains the unmodified [Alpine Linux 3.23.8 Virtual x86-64 ISO](https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/x86_64/alpine-virt-3.23.8-x86_64.iso). OmniOS checks its SHA-256 during packaging and again before adding it to a user's image library. Alpine provides its [package build recipes](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.23-stable) and [release archives](https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/x86_64/).
