#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
umask 022
here=$(dirname "$(realpath "$0")")
workspace=$(realpath "$here/../..")
if [[ ! -d $workspace/linux-mainline-pkr110 && -d $workspace/../linux-mainline-pkr110 ]]; then
    workspace=$(realpath "$workspace/..")
fi
ack="$workspace/aosp_kernel_sm8750_7.3"
src="$workspace/linux-mainline-pkr110"
PROFILE=${PROFILE:-generic}
case $PROFILE in
    generic) out="$ack/out/audit/mainline-arm64" ;;
    hummer) out="$ack/out/audit/mainline-hummer" ;;
    *) echo "PROFILE must be generic or hummer" >&2; exit 2 ;;
esac
if [[ -n ${PKR110_MAINLINE_OUT:-} ]]; then
    out=$(realpath -m -- "$PKR110_MAINLINE_OUT")
fi
if [[ ${USE_HOST_LLVM:-0} != 1 ]]; then
    # Reuse the compiler bundle selected by the checked-out ACK.
    # shellcheck source=/dev/null
    source "$ack/build/common.sh"
    # Proc macros load into the Android Rust host process, which uses musl.
    export PROCMACROLDFLAGS="${PROCMACROLDFLAGS:-${KBUILD_PROCMACROLDFLAGS:-}}"
fi
export ARCH=arm64 LLVM=1 LLVM_IAS=1 KBUILD_OUTPUT="$out"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export PATH="$ack/out/audit/dt-venv/bin:$PATH"
cd "$src"
[[ ${JOBS:=3} =~ ^[1-9][0-9]*$ ]] || exit 2
target=qcom/sm8750-oneplus-hummer.dtb
board="$out/arch/arm64/boot/dts/$target"
required=(
    ARCH_QCOM ARM64_4K_PAGES ARM_SMMU ARM_SMMU_QCOM ARM_QCOM_CPUFREQ_HW
    PCI_HOST_GENERIC ARM_PSCI_CPUIDLE ARM_PSCI_CPUIDLE_DOMAIN CPU_FREQ_DEFAULT_GOV_SCHEDUTIL
    ARM_SCMI_CPUFREQ ARM_SCMI_TRANSPORT_MAILBOX ARM_SCMI_PERF_DOMAIN CPU_FREQ_THERMAL THERMAL_OF
    SPMI_MSM_PMIC_ARB QCOM_RPMH QCOM_COMMAND_DB QCOM_CLK_RPMH QCOM_IPCC
    BLK_DEV_SD
    QCOM_SCM REGULATOR_QCOM_RPMH MFD_SPMI_PMIC PINCTRL_SM8750
    PINCTRL_QCOM_SPMI_PMIC INTERCONNECT_QCOM_SM8750
    SM_GCC_8750 SM_TCSRCC_8750 QCOM_CPUCP_MBOX
    QCOM_TSENS QCOM_SPMI_TEMP_ALARM QCOM_AOSS_QMP
    IIO QCOM_SPMI_ADC_TM5_GEN3 QCOM_SPMI_ADC5_GEN3
    INPUT_PM8941_PWRKEY KEYBOARD_GPIO POWER_RESET_QCOM_PON RTC_DRV_PM8XXX
    SCSI_UFSHCD SCSI_UFS_QCOM QCOM_INLINE_CRYPTO_ENGINE PHY_QCOM_QMP PHY_QCOM_QMP_UFS
    USB_DWC3_QCOM USB_GADGET PHY_QCOM_M31_EUSB PHY_QCOM_EUSB2_REPEATER
    SERIAL_AMBA_PL011_CONSOLE VIRTIO_PCI VIRTIO_BLK
    RUST ANDROID_BINDER_IPC_RUST BLK_DEV_INITRD
    EXT4_FS EROFS_FS EROFS_FS_XATTR EROFS_FS_ZIP EROFS_FS_SECURITY
    PSI CGROUPS CGROUP_SCHED CPUSETS CPUSETS_V1 UCLAMP_TASK
    UCLAMP_TASK_GROUP MEMCG SWAP ZSMALLOC ZRAM ZRAM_BACKEND_LZ4
    LTO_NONE DEBUG_INFO_NONE
)
if [[ $PROFILE == hummer ]]; then
    required+=(
        QCOM_SOCINFO QCOM_LLCC QCOM_PDC
        USB_CONFIGFS USB_CONFIGFS_F_FS USB_CONFIGFS_ACM USB_CONFIGFS_NCM
        SPI_QCOM_GENI QCOM_GPI_DMA RC_CORE LIRC IR_SPI
    )
fi

check_config() {
    local symbol failed=0
    for symbol in "${required[@]}"; do
        if ! grep -qx "CONFIG_$symbol=y" "$out/.config"; then
            echo "Review CONFIG_$symbol" >&2
            failed=1
        fi
    done
    return "$failed"
}
case ${1:-help} in
    config)
        make -j"$JOBS" rustavailable
        make -j"$JOBS" defconfig
        cp "$out/.config" "$out/upstream-defconfig"
        flags=(-d DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT -d DEBUG_INFO_BTF)
        if [[ $PROFILE == hummer ]]; then
            # Only trim platform selections, including new ones added by upstream.
            while read -r symbol; do
                [[ $symbol == ARCH_QCOM ]] || flags+=(-d "$symbol")
            done < <(awk '$1 == "config" && $2 ~ /^ARCH_/ {print $2}' arch/arm64/Kconfig.platforms)
        fi
        for symbol in "${required[@]}"; do flags+=(-e "$symbol"); done
        scripts/config --file "$out/.config" "${flags[@]}"
        make -j"$JOBS" olddefconfig
        scripts/diffconfig "$out/upstream-defconfig" "$out/.config" > "$out/hummer.diffconfig"
        check_config
        ;;
    board)
        check_config
        dt-doc-validate Documentation/devicetree/bindings/arm/qcom.yaml
        make -j"$JOBS" CHECK_DTBS=y "$target"
        schema="$out/Documentation/devicetree/bindings/processed-schema.json"
        [[ -s $schema && -s $board ]]
        dt-validate -s "$schema" "$board" > "$out/hummer.validation" 2>&1 || {
            cat "$out/hummer.validation" >&2
            exit 1
        }
        if [[ -s $out/hummer.validation ]]; then
            cat "$out/hummer.validation" >&2
            exit 1
        fi
        python3 -B "$here/compare_board.py" "$board" "$ack/out/dtbs/merged"
        python3 -BO "$here/test_board.py" "$board" "$ack/out/dtbs/merged"
        ;;
    kernel)
        check_config
        make -j"$JOBS" Image "$target"
        check_config
        cat "$out/include/config/kernel.release"
        image="$out/arch/arm64/boot/Image"
        sha256sum "$image" "$board" "$out/.config"
        python3 -B - "$image" "$PROFILE" <<'PY_CHECK'
from pathlib import Path
import struct
import sys

image = Path(sys.argv[1])
with image.open("rb") as stream:
    header = stream.read(64)
size, flags = struct.unpack_from("<QQ", header, 16)
if header[56:60] != b"ARMd" or flags & 7 != 2 or not 2**20 < image.stat().st_size <= size:
    raise SystemExit("Expected a valid little-endian ARM64 4 KiB Image")
print(f"Runtime size {size} bytes ({size / 2**20:.3f} MiB)")
if size >= 39 * 2**20:
    print("Over PKR110 image limit. Keep this build in QEMU only.", file=sys.stderr)
    if sys.argv[2] == "hummer":
        raise SystemExit(1)
PY_CHECK
        ;;
    *)
        echo "Usage: $0 {config|board|kernel}" >&2
        exit 2
        ;;
esac
