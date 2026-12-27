# PKR110 on upstream Linux

The `experiment/pkr110-mainline` branch in `linux-mainline-pkr110` is a local ARM64 board experiment for OnePlus Ace 5 Pro, project 24811, code name hummer. Its Snapdragon 8 Elite (Qualcomm SM8750, Sun) has six performance and two prime Oryon cores. The branch uses upstream drivers and bindings. The ACK, OnePlusOSS and YAAP source trees stay independent.

## Build from the workspace root

Use a shell with the normal kernel build dependencies and Python libfdt. The local dt-schema virtual environment lives in `aosp_kernel_sm8750_7.3/out/audit/dt-venv`. The script selects the ACK checkout's LLVM and Rust toolchains. Set `USE_HOST_LLVM=1` for a compatible host installation. Generate the four Hummer DTBs from the ACK tree first.

```bash
umask 022
export PROFILE=hummer JOBS=3
export PKR110_MAINLINE_OUT="$PWD/aosp_kernel_sm8750_7.3/out/audit/mainline-hummer-local"
bash tools/pkr110-mainline/build.sh config
bash tools/pkr110-mainline/build.sh board
bash tools/pkr110-mainline/build.sh kernel
```

Run under resource limits on a shared host. Regenerate the configuration after updating Linux. Both profiles start from the current upstream arm64 defconfig. `hummer` trims other platform selections and keeps drivers needed for early board testing built in. `generic` retains other platforms for virtual testing. Give each profile its own output directory. Without `PKR110_MAINLINE_OUT`, the builds use `aosp_kernel_sm8750_7.3/out/audit/mainline-hummer` and `mainline-arm64` respectively. Use a fresh directory to preserve archived builds.

The Hummer build includes GENI SPI, GPI DMA, LIRC and IR SPI. The board
keeps the IR LED disabled until the parent supply for PM8550 L9B is
confirmed. Compiling the controller does not establish that the LED works.

## Coverage

The board check validates the compiled DTB against upstream schemas and the four locally merged Sun references. It checks static memory reservations, SPMI addresses, reference clocks, power and volume keys, UFS, device-mode USB 2.0, PMIC ADC inputs, CPU clusters, SCMI channels, PSCI idle parameters and TSENS. Negative fixtures perturb the DTB in memory.

USB comparisons include the LPM/HPM parent rail and five board settings for the eUSB2 repeater. The Sun tuning sequence also writes USB2 slew (offset 0x55, value 2). The current upstream binding lacks this control. Leave slew unchanged and review any new downstream value before updating the reference. The tests do not establish signal quality on hardware.

Upstream SM8750 follows the Sun v2 thermal routing observed in the saved Hummer device tree. Sun v1 routes eight DSP and DDR channels to a different controller. The comparator checks this known difference explicitly. Use the v2 board description only for v2 work. Six PM8550 family alarm devices use ADC5 Gen3 die temperature channels. The PMI H0108 charger uses the existing stage alarm while Gen4 ADC compatibility remains unverified.

The ADC5 Gen3 check covers 20 active channels. It verifies the PM8550 ground, 1.25 V and VPH_PWR inputs, including the 1 to 3 divider for VPH_PWR. The eight thermistors require ratiometric conversion, a 200 microsecond settling time and a direct thermal monitor link. Each upstream zone only reports the reading. The comparator rejects new trip points and polling on these zones for review. The vendor die channel on SID 5 carries a VS label even though the active PMIC GPIO device uses the VE binding. The comparison uses the hardware address and routing for die channels.

For a read-only check against an already built profile, use the same output path and merged Sun references as the build.

```bash
umask 022
ack=aosp_kernel_sm8750_7.3
board="$PKR110_MAINLINE_OUT/arch/arm64/boot/dts/qcom/sm8750-oneplus-hummer.dtb"
"$ack/out/audit/dt-venv/bin/python" -B tools/pkr110-mainline/compare_board.py "$board" "$ack/out/dtbs/merged"
"$ack/out/audit/dt-venv/bin/python" -BO tools/pkr110-mainline/test_board.py "$board" "$ack/out/dtbs/merged"
```

## Virtual test

```bash
umask 022
cd aosp_kernel_sm8750_7.3
export ANDROID_NDK_HOME=/opt/android-ndk
python3 -B build/ramtest/check_image.py --upstream-out "$PKR110_MAINLINE_OUT" /path/to/raw/system.img
```

QEMU uses its own virtual machine description. This exercises kernel and Android interfaces only. It cannot validate board wiring, PLLs, sleep current or on-device boot. Keep these images separate from Android packaging. The generic build may exceed the handset's 39 MiB runtime size budget. The branch lacks full display, networking, GPU, camera, modem, sound, battery and ColorOS driver coverage. No physical handoff or flash procedure is provided.
