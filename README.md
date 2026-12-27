# OnePlus Ace 5 Pro on upstream Linux

This experiment adds initial SM8750 board support for PKR110 (Hummer, 24811).
The [12 patches](patches/) apply to [Linus Torvalds' Linux tree](https://github.com/torvalds/linux/commit/a79543c10b2022bbe6bc557a4c2f945f3b959e9e).
The separate [ACK branch](https://github.com/yuioto/kernel_oneplus_sm8750-manifest/tree/yukire-aosp-7.3)
provides the Android kernel, toolchain setup and reference device trees.

## Reproduce the source tree

Start in a fresh workspace. The manifest pins the tested Linux snapshot so
that the series can be replayed even while upstream development continues.
The Android source manifest is independent. Avoid syncing over a patched
checkout. The example uses your configured Git signing key.

```bash
set -e
umask 022
repo init -u https://github.com/yuioto/kernel_oneplus_sm8750-manifest.git -b experiment/pkr110-mainline
repo sync -c -j2
linux=linux-mainline-pkr110
test "$(git -C "$linux" rev-parse HEAD)" = a79543c10b2022bbe6bc557a4c2f945f3b959e9e
git -C "$linux" switch -c work/hummer-linux
git -C "$linux" am -S "$PWD"/hummer-mainline/patches/*.patch
test "$(git -C "$linux" rev-parse 'HEAD^{tree}')" = 658b789f0e8041052c999f25e3b9ee2302572c3c
```

The final tree ID checks source content across different local commit
signatures. [Build and validation instructions](tools/pkr110-mainline/README.md)
use a sibling `aosp_kernel_sm8750_7.3` directory for the toolchain and the
four merged Sun reference DTBs. Build those references first.

## Current tests and limits

The Hummer profile passed the ARM64 kernel build, DT schema checks and
board comparisons. QEMU ran Android image and ART checks with Rust Binder
on a virtual machine. The Hummer device tree has no physical boot result.
The IR SPI supply change builds with GENI SPI and GPI DMA. The LED stays
disabled pending confirmation of its parent supply. Display, graphics,
radios, audio, cameras and power management need further board work.

Do not install this experiment on a daily device or combine it with ACK
modules. This repository distributes source and host tools only.
