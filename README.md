# OnePlus SM8750 (PKR110 / `hummer`) Clean-Room AOSP Kernel Manifest

Clean-room Linux 6.6 GKI kernel workspace manifest for **OnePlus Ace 5 Pro (`PKR110` / `hummer` / Qualcomm SM8750 `sun` / `pakala`)**, constructed strictly from official **Google Android Common Kernel (ACK)** and **Qualcomm CodeLinaro (CLO)** upstream sources with full upstream Git history preserved.

## Architecture: Single-Tree Core + Modular CLO Techpacks

Unlike Qualcomm/OEM's upstream dual-tree (`common` + `msm-kernel`) layout—which duplicates the entire Linux 6.6 tree solely to satisfy binary GKI certification and decouple vendor `.ko` builds from stock `boot.img`—this AOSP kernel uses a **single-tree core kernel** paired with independent CLO module and devicetree repositories:

| Repository | Path | Contents |
| --- | --- | --- |
| [`kernel_oneplus_sm8750`](https://github.com/yuioto/kernel_oneplus_sm8750) | `kernel/oneplus/sm8750` | Unified Linux 6.6 core kernel (Google ACK `android15-6.6` + Qualcomm CLO `kernel/qcom`) |
| [`kernel_oneplus_sm8750-devicetrees`](https://github.com/yuioto/kernel_oneplus_sm8750-devicetrees) | `kernel/oneplus/sm8750-devicetrees` | Qualcomm CLO base SoC devicetrees (`arch/arm64/boot/dts/vendor`) |
| [`kernel_oneplus_sm8750-modules`](https://github.com/yuioto/kernel_oneplus_sm8750-modules) | `kernel/oneplus/sm8750-modules` | 43 Qualcomm CLO out-of-tree kernel module & techpack devicetree subtrees |

## Branches

- **`android15-6.6-clo`**: Pure upstream baseline (ACK `android15-6.6` `6.6.144` + CLO `KERNEL.PLATFORM.4.0.r1-18900-kernel.0` / `LA.VENDOR.15.4.0.r1-22500-pakala.QSSI16.0`), zero OEM or distribution modifications.
- **`yukire-aosp`**: Feature-complete PKR110 (`hummer`) AOSP distribution branch — three-way merged with official **OnePlusOSS** (`oneplus/sm8750_b_16.0.0_oneplus_ace5_pro`, preserving all newer ACK `6.6.144` and CLO `18900`/`22500` fixes) including:
  - PKR110 (`hummer-24811-sun-overlay.dts`) & Oplus PMIC/SoC devicetrees
  - Full Oplus hardware driver suite (SuperVOOC/UFCS/PPS `oplus_chg_v2`, touchpanel, RichTap `oplus_haptic` vibrator, `oplus_fp` biometrics, `oplus_nfc`/`thn31`, `camera_aw37004`, smart PA audio, OLED HBM/LHBM/AOD display, UFS TurboWrite/HID, sensors, `oproject`/`device_info`)
  - Clean distribution fragment (`arch/arm64/configs/vendor/hummer_aosp.config`: `-yukire-4k`, BBR, Lazy RCU, built-in `zsmalloc`/`zswap` off by default)

## Upstream Baseline Versions

- **Google ACK**: `https://android.googlesource.com/kernel/common` (`android15-6.6`, Linux `6.6.144`)
- **Qualcomm CLO Kernel**: `KERNEL.PLATFORM.4.0.r1-18900-kernel.0` (`AU_LINUX_KERNEL.PLATFORM.4.0.R1.00.00.00.061.189`)
- **Qualcomm CLO Vendor**: `LA.VENDOR.15.4.0.r1-22500-pakala.QSSI16.0`
- **OnePlusOSS Upstream**: `oneplus/sm8750_b_16.0.0_oneplus_ace5_pro` (`5e9ee9288` / `48d6e0ff`, three-way merged against CLO `11100` / `1168.150` base)
  - Audio: `AU_TECHPACK_AUDIO_HANDSET.LA.10.0.R1.00.00.00.000.086`
  - BT/FM: `AU_TECHPACK_BTFM.LA.1.0.R1.00.00.00.000.091`
  - Camera: `AU_TECHPACK_CAMERA.LA.5.0.R1.00.00.00.000.101`
  - CV (EVA): `AU_TECHPACK_CV.LA.2.1.R1.00.00.00.000.049`
  - Display & MM: `AU_TECHPACK_DISPLAY.LA.5.0.R1.00.00.00.000.089`
  - Graphics (KGSL): `AU_TECHPACK_GRAPHICS.LA.15.0.R1.00.00.00.000.086`
  - Video & MMRM: `AU_TECHPACK_VIDEO.LA.5.0.R1.00.00.00.000.077`
  - WLAN: `AU_TECHPACK_WLAN.LA.1.0.R1.00.00.00.000.103`

## Sync Usage

```bash
# Sync distribution branch (yukire-aosp)
repo init -u https://github.com/yuioto/kernel_oneplus_sm8750-manifest.git -b yukire-aosp -m default.xml
repo sync -c -j$(nproc)

# Or sync pure upstream ACK + CLO baseline
repo init -u https://github.com/yuioto/kernel_oneplus_sm8750-manifest.git -b yukire-aosp -m clo-baseline.xml
repo sync -c -j$(nproc)
```
