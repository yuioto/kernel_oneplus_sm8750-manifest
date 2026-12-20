# OnePlus Ace 5 Pro (PKR110 / `hummer` / SM8750) — Strict GKI `android18-7.3` AOSP Kernel

Generic, 100% open-source AOSP kernel workspace for **OnePlus Ace 5 Pro (`PKR110` / `hummer` / project `24811` / Qualcomm SM8750 `sun`)** ported to **Google ACK `android18-7.3` (Linux `7.3.1`)** under the **Strict GKI** architecture, following AOSP upstream `kernel/manifest` and three-partition GKI (`system_dlkm` / `vendor_boot` / `vendor_dlkm`) conventions.

## AOSP Upstream Layout

| Repository | AOSP Sync Path | Role |
| --- | --- | --- |
| `https://android.googlesource.com/kernel/common` (`android18-7.3`) | `common` | **Unmodified** upstream Google ACK `android18-7.3` core kernel (`0 bytes` source diff, core `CONFIG_WERROR=y` preserved) |
| [`yuioto/kernel_oneplus_sm8750-devicetrees`](https://github.com/yuioto/kernel_oneplus_sm8750-devicetrees) (`yukire-aosp-7.3`) | `private/devices/oneplus/sm8750-devicetrees` | SM8750 (`sun` / `sun-v2`) base SoC devicetrees & PKR110 (`hummer-24811`) board overlays |
| [`yuioto/kernel_oneplus_sm8750-modules`](https://github.com/yuioto/kernel_oneplus_sm8750-modules) (`yukire-aosp-7.3`) | `private/devices/oneplus/sm8750-modules` | All out-of-tree `.ko` modules (270 modules across 32 Kbuild stages), `qcom-gki-compat.ko` shim, techpack devicetrees, and `build/` pipeline (linked to `build/` & `build_hummer.sh`) |

### Strict GKI Invariants
1. **Zero Core Kernel Diff**: `common` stays strictly unmodified upstream Google ACK `android18-7.3` (ThinLTO `Image`, ARM64 header `image_size < 39 MiB` for Qualcomm ABL compatibility).
2. **Compatibility Shim**: Missing GKI core exports needed by out-of-tree SoC drivers live in `qcom-gki-compat.ko`, pinned first in `vendor_boot/lib/modules/modules.load`.
3. **Generic AOSP**: No distribution-specific assumptions (works across any AOSP-based ROM); ColorOS-only DFT/telemetry hooks are stripped or guarded.
4. **Complete PKR110 Hardware Coverage**:
   - **SoC Base, Sleep & Power**: RPMh, CMD-DB, SPMI/I2C PMIC, PDC, SCM, TZMem, Pinctrl (incl. `qcom,pmiv0108-gpio`), all `sun` clocks, LLCC, Interconnect, ARM SMMU, DMA-Heaps/MemBuf, GLINK/SMEM/QRTR/Sysmon/Memshare/Sharedmem/CDSPRM, QFPROM/TRNG, UFS + ICE inline crypto, I3C/I2C/SPI/UART GENI, USB/DWC3/UCSI/EUD/`usb_f_gsi`, physical keys (`qcom-pon`, `pm8941-pwrkey`, `reboot-mode`), PMIC VADC/temp-alarm/GLINK-ADC, `qti-fixed-regulator`, `leds-qti-flash`, LPM/CPUSS sleep stats, CPUCP/SCMI/DCVS/BWMON/MEMLAT, BCL/OCP/QMI thermal & CPUfreq/devfreq/DDR cooling, `qcom-hv-haptics`.
   - **Display, Touch & GPU**: `display-drivers` (`msm_drm.ko`, BOE X2 `AA590_P_3_A0020`), `oplus_bsp_synaptics_tcm2.ko` (`synaptics,tcm-spi-hbp`), `graphics-kernel` (`msm_kgsl.ko` + Synx + `governor_msm_adreno_tz` / `governor_gpubw_mon`).
   - **Power, Thermal & Charging**: `oplus_chg_v2.ko` + `ufcs_class.ko` (`bq27541` + `sc8547d` + `adsp-voocphy` / SuperVOOC / PPS / UFCS), `horae_shell_temp.ko` (`shell_back` / `shell_frame` / `shell_front`). Recovery display, touch, keys, VADC, and off-mode charging are promoted into Stage-1 `vendor_boot`.
   - **Connectivity, Audio, Security & Peripherals**: `securemsm-kernel`, `dsp-kernel`, `spu-kernel`, `dataipa`, `datarmnet*`, `wlan-platform` (`cnss2`) + `qcacld-3.0` (`qca_cld3_peach_v2`), `bt-kernel`, `audio-kernel` + Oplus `sia91xx` + `hdmi_dlkm` + `snd-soc-hdmi-codec` + `snd-usb-audio-qmi`, `nxp-nci` (`SN220`), `qbt_handler` + `oplus_bsp_uff_fp_driver`, Alert Slider (`oplus_bsp_tri_key` + `oplus_ak09970`), IR Blaster (`oplus_bsp_ir_core` + `oplus_bsp_kookong_ir_spi`), `oplus_bsp_haptic_feedback`, `oplus_sensor` + `ssc_interact`.
   - **Multimedia & Camera**: `mm-drivers` (`msm_hw_fence`, `sync_fence`, `msm_ext_display`), `mmrm-driver`, `synx-kernel`, `video-driver` (`msm_video.ko`, Iris35), `eva-kernel` (`msm-eva.ko`), `camera-kernel` (`camera.ko`) + `oplus/kernel/camera` (`camera_extension.ko`).

## Toolchain & Host Build Tools

`default.xml` intentionally omits multi-gigabyte prebuilt toolchains so `repo sync` stays lightweight. Before building, provide the ACK `android18-7.3` toolchain pinned in `common/bazel/constants.scl` (`clang-r596125` / Clang 22.0.2) and Android `kernel-build-tools` (`dtc` 1.6.0, `fdtoverlay`, `fdtoverlaymerge`, `mkdtboimg`):

- Place `clang-r596125` under `prebuilts/clang-r596125/` (or set `CLANG_BIN=/path/to/clang/bin`).
- Place AOSP `prebuilts/kernel-build-tools` under `prebuilts/kernel-build-tools/` (or set `KBT_BIN=/path/to/kernel-build-tools/linux-x86/bin`, or individual `DTC`, `FDTOVERLAY`, `FDTOVERLAYMERGE`, `MKDTBOIMG` overrides; optionally `OPLUS_HOST_REF` if reusing an existing OnePlusOSS tree's host tools).
- Host utilities: `depmod`, `fdtget`, `fdtput` (from `dtc` / `device-tree-compiler`), `python3`, `ccache` (optional).

## Sync & Build

```bash
repo init -u https://github.com/yuioto/kernel_oneplus_sm8750-manifest.git -b yukire-aosp-7.3 -m default.xml
repo sync -c -j$(nproc)

# Build unmodified ACK 7.3 Image + in-tree GKI modules + 32 OOT stages + DTBs + AOSP prebuilt dist
./build_hummer.sh --all
```

### AOSP Prebuilt Output Layout (`out/dist/`)

Drop `out/dist/` directly into an AOSP device kernel prebuilt directory (e.g. `device/oneplus/hummer-kernel/`) and include `BoardConfigKernel.mk`:

- `Image`, `System.map`, `Module.symvers` — unmodified Strict GKI ThinLTO kernel
- `dtb.img` — concatenated `sun-soc.dtb` + `sun-v2-soc.dtb`
- `dtbo.img` — Android DTBO table (`page_size=4096`) containing merged `hummer-24811-T0.dtbo` and `hummer-24811-evb.dtbo`
- `dtbs/` — SoC-merged base DTBs (`sun-soc.dtb`, `sun-v2-soc.dtb`, consumed by `BOARD_PREBUILT_DTBIMAGE_DIR`) and board-merged DTBOs (`hummer-24811-{T0,evb}.dtbo`)
- `system_dlkm/lib/modules/` — stripped in-tree ACK 7.3 GKI modules (from `common/bazel/modules_private.bzl`) + `modules.{load,dep,alias,softdep,order,blocklist}`
- `vendor_boot/lib/modules/` — stripped Stage-1 `.ko` + topologically-sorted `modules.load` (`qcom-gki-compat.ko` first) + `modules.{dep,alias,softdep,order,blocklist}`
- `vendor_dlkm/lib/modules/` — stripped Stage-2 `.ko` + topologically-sorted `modules.load` + `modules.{dep,alias,softdep,order,blocklist}`
- `BoardConfigKernel.mk` — standard AOSP `BOARD_*_KERNEL_MODULES*` integration makefile
