# OnePlus Ace 5 Pro (PKR110) on Android Common Kernel 7.3

This workspace builds a 4 KiB kernel, device trees and Android module
partitions for Hummer (24811, Snapdragon 8 Elite, SM8750 Sun). The
manifest tracks Google's `android18-7.3` branch. Board integration lives
outside the ACK source tree.

| Source | Checkout path | Tested revision |
| --- | --- | --- |
| [Google ACK](https://android.googlesource.com/kernel/common/+/a382fd8665382458f59ac1c6ab4bc77c881d5930) | `common` | `a382fd866538` |
| [Sun and Hummer device trees](https://github.com/yuioto/kernel_oneplus_sm8750-devicetrees/tree/yukire-aosp-7.3) | `private/devices/oneplus/sm8750-devicetrees` | `24dfe98a46e8` |
| [Drivers and build tools](https://github.com/yuioto/kernel_oneplus_sm8750-modules/tree/yukire-aosp-7.3) | `private/devices/oneplus/sm8750-modules` | `cbd12dce11` drivers, `e139d16d2f` tools |

For Android integration, see the [shared AOSP device tree](https://github.com/yuioto/android_device_oneplus_hummer/tree/aosp-17)
and the [YAAP adapter](https://github.com/yuioto/android_device_oneplus_hummer/tree/seventeen).
The [upstream Linux experiment](https://github.com/yuioto/kernel_oneplus_sm8750-manifest/tree/experiment/pkr110-mainline)
uses its own kernel, configuration and device tree.

## Sync and build

```sh
umask 022
repo init -u https://github.com/yuioto/kernel_oneplus_sm8750-manifest.git -b yukire-aosp-7.3
repo sync -c -j4
```

Supply host tools separately. The manifest omits compiler downloads.

- Read `common/bazel/constants.scl` for the selected compiler versions.
  This build used `prebuilts/clang-r596125/bin` and
  `prebuilts/rust-1.98.1.p1/bin`. Set `CLANG_BIN` and `RUST_BIN` to
  override those directories. Use compatible Rust sources, compiler
  runtime and bindgen (tested with 0.72.1 and libclang 22). For Android
  Rust host tools built against musl, provide the matching host linker
  inputs through `KBUILD_PROCMACROLDFLAGS` or the layout in `build/common.sh`.
- Provide Android `dtc`, `fdtoverlay`, `fdtoverlaymerge` and `mkdtboimg`
  through `KBT_BIN`, or set `OPLUS_HOST_REF` to the configured OnePlusOSS
  workspace. Standalone testing used the vendor DTC 1.6.0. The Android
  build used its platform DTC 1.7 and produced identical DT outputs.
- Install the usual kernel host build dependencies, Python 3, OpenSSL,
  kmod, `fdtget`, `fdtput` and Python cryptography for the signed USB
  workflow. Set `JOBS` to fit the host. Use a clean ACK checkout.

```sh
set -e
umask 022
JOBS=5 ./build_hummer.sh --all
(cd out/dist && sha256sum --check --quiet SHA256SUMS)
```

The build starts from `gki_defconfig`, disables BTF for the bootloader
image budget and keeps Rust Binder, GENDWARFKSYMS, WERROR, MODVERSIONS
and LTO_NONE enabled. Check the ARM64 runtime image size against the
39 MiB ceiling after updates. The 7.3.2 standalone build used 38,141,952
bytes. The build runs 32 external module stages and assembles `out/dist`
with the kernel, module metadata, DTB and DTBO images, `BoardConfigKernel.mk`
and checksums. Keep each kernel and its signed modules together.

## What has been tested

The 7.3.2 build produced 147 modules in `vendor_boot`, 89 in
`system_dlkm` and 127 in `vendor_dlkm`. The dependency and symbol checks
covered 24,010 versioned imports. The physical RAM test loaded 74 bootstrap
and 110 signed USB modules. QEMU covered 362 modules including 179
outside the phone test. Module loading alone cannot establish working
peripherals or power consumption.

The [RAM diagnostic guide](https://github.com/yuioto/kernel_oneplus_sm8750-modules/blob/yukire-aosp-7.3/build/ramtest/hummer/README.md)
covers building a reusable diagnostic, compiling an individual module
with `build/build_modules.sh --ram-ko`, signing its dependency set and
checking the packet offline. Keep private signing keys outside Git.
Use [offline image checks](https://github.com/yuioto/kernel_oneplus_sm8750-modules/blob/yukire-aosp-7.3/build/ramtest/README.md)
for raw Android system images. A new Android build is only needed for
system integration checks.

**Do not flash this distribution on a stock device.** Stock recovery and
ColorOS 6.6 modules require their original kernel. The RAM test excludes
persistent storage and secure hardware, and never starts Android. A full
on-device Android boot, suspend, charging and radio operation remain open.
