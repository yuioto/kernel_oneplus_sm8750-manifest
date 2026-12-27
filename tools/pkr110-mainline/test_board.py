#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that the board comparison rejects mismatched device descriptions."""
import os
import sys
import unittest
from pathlib import Path

from compare_board import Board, compare, covers

ROOT = Path(__file__).resolve().parents[2] / "aosp_kernel_sm8750_7.3/out"
OUT = Path(os.environ.get("PKR110_MAINLINE_OUT", ROOT / "audit/mainline-hummer"))
DTB = OUT / "arch/arm64/boot/dts/qcom/sm8750-oneplus-hummer.dtb"
MERGED = ROOT / "dtbs/merged"


class HummerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ack = Board(MERGED / "sun-v2-hummer-24811.dtb")

    def test_holes_and_protection(self):
        self.assertTrue(covers([(1, 2, True), (2, 4, True)], 1, 3, True))
        self.assertFalse(covers([(1, 2, True), (3, 4, True)], 1, 4, True))
        self.assertFalse(covers([(1, 2, True), (2, 4, False)], 1, 4, True))
        self.assertFalse(covers([(1, 2, True)], 1, 3, False))

    def test_splash(self):
        b = Board(DTB)
        b.dt.delprop(b.dt.path_offset("/reserved-memory/splash@fc800000"), "no-map")
        with self.assertRaisesRegex(ValueError, "splash must be no-map"):
            compare(b, self.ack)

    def test_reservations(self):
        for size, message in ((0x3a80000, "missing range"), (0x7000000, "overlap")):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                n = b.dt.path_offset("/reserved-memory/adspslpi@9ee00000")
                b.dt.setprop(n, "reg", bytes(b.dt.getprop(n, "reg"))[:12] + size.to_bytes(4, "big"))
                compare(b, self.ack)

    def test_pmic_monitors(self):
        for change, message in (("channel", "wrong ADC5 input"), ("interrupt", "pmic_monitors differ"),
                                ("prescale", "pmic_monitors differ"), ("reg", "incomplete PMIC")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                adc = b.by_compat("qcom,spmi-adc5-gen3")
                channel = b.dt.subnode_offset(adc, "channel@103")
                if change == "channel":
                    n = next(k for k in b.nodes if b.match(k, "qcom,spmi-temp-alarm")
                             and b.cells(k, "interrupts")[0] == 1)
                    data = bytes(b.dt.getprop(n, "io-channels"))
                    b.dt.setprop(n, "io-channels", data[:4] + (0x303).to_bytes(4, "big"))
                elif change == "interrupt":
                    data = bytes(b.dt.getprop(adc, "interrupts-extended"))
                    b.dt.setprop(adc, "interrupts-extended", data[:-4] + (2).to_bytes(4, "big"))
                elif change == "prescale":
                    b.dt.setprop(channel, "qcom,pre-scaling", (1).to_bytes(4, "big") + (3).to_bytes(4, "big"))
                else:
                    b.dt.setprop_u32(channel, "reg", 0x101)
                compare(b, self.ack)

    def test_board_inputs(self):
        for change, message in (("scale", "properties at 0x18e"), ("settle", "properties at 0x144"),
                                ("bias", "properties at 0x144"), ("tm", "properties at 0x144"),
                                ("duplicate", "duplicate ADC5 input"), ("routing", "duplicate ADC5 zone"),
                                ("label", "board labels differ"), ("policy", "unexpected policy"),
                                ("gen4", "unexpected Gen4"), ("missing", "incomplete ADC5 channel")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                b.dt.resize(b.dt.totalsize() + 512)
                adc = b.by_compat("qcom,spmi-adc5-gen3")
                skin = b.dt.subnode_offset(adc, "channel@144")
                vph = b.dt.subnode_offset(adc, "channel@18e")
                zone = b.dt.path_offset("/thermal-zones/skin-thermal")
                if change == "scale":
                    b.dt.setprop(vph, "qcom,pre-scaling", b.prop(skin, "qcom,pre-scaling"))
                elif change == "settle":
                    b.dt.setprop_u32(skin, "qcom,hw-settle-time", 100)
                elif change == "bias":
                    b.dt.delprop(skin, "qcom,ratiometric")
                elif change == "tm":
                    b.dt.delprop(skin, "qcom,adc-tm")
                elif change == "duplicate":
                    b.dt.setprop_u32(skin, "reg", 0x103)
                elif change == "routing":
                    other = b.dt.path_offset("/thermal-zones/xo-thermal")
                    b.dt.setprop(zone, "thermal-sensors", b.prop(other, "thermal-sensors"))
                elif change == "label":
                    b.dt.setprop(vph, "label", b"wrong\0")
                elif change == "policy":
                    b.dt.setprop_u32(zone, "polling-delay", 1000)
                elif change == "gen4":
                    b.dt.setprop(skin, "qcom,adc5-gen4", b"")
                else:
                    b.dt.del_node(vph)
                b.nodes = list(b.walk(0))
                if change == "label":
                    compare(b, self.ack)
                else:
                    b.board_inputs(vendor=False)

    def test_cpu_topology(self):
        for change, message in (("domain", "wrong SCMI"), ("cpu", "six plus two"),
                                ("mailbox", "cpucp differ"), ("idle", "cpus differ"),
                                ("model", "wrong Oryon")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                cpu = b.dt.path_offset("/cpus/cpu@10000")
                if change == "domain":
                    data = bytes(b.dt.getprop(cpu, "power-domains"))
                    b.dt.setprop(cpu, "power-domains", data[:-4] + bytes(4))
                elif change == "cpu":
                    b.dt.setprop(cpu, "reg", bytes(8))
                elif change == "mailbox":
                    n = b.by_compat("arm,scmi")
                    data = bytes(b.dt.getprop(n, "mboxes"))
                    b.dt.setprop(n, "mboxes", data[:-4] + bytes(4))
                elif change == "idle":
                    state = b.ref(b.ref(cpu, "power-domains"), "domain-idle-states")
                    b.dt.setprop_u32(state, "exit-latency-us", 8)
                else:
                    b.dt.setprop(cpu, "compatible", b"qcom,other\0")
                compare(b, self.ack)

    def test_tsens(self):
        for change, message in (("channel", "duplicate TSENS"), ("count", "incomplete TSENS"),
                                ("interrupt", "TSENS routing"), ("label", "TSENS routing")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                zone = b.dt.path_offset("/thermal-zones/cpu-0-0-0-thermal")
                sensor = b.ref(zone, "thermal-sensors")
                if change == "channel":
                    data = bytes(b.dt.getprop(zone, "thermal-sensors"))
                    b.dt.setprop(zone, "thermal-sensors", data[:4] + bytes(4))
                elif change == "count":
                    b.dt.setprop_u32(sensor, "#qcom,sensors", 14)
                elif change == "interrupt":
                    data = bytes(b.dt.getprop(sensor, "interrupts"))
                    b.dt.setprop(sensor, "interrupts", data[:-4] + bytes(4))
                else:
                    b.dt.set_name(zone, "cpu-0-7-0-thermal")
                compare(b, self.ack)

    def test_keys(self):
        b = Board(DTB)
        b.dt.setprop_u32(b.by_compat("qcom,pmk8350-resin"), "linux,code", 114)
        with self.assertRaisesRegex(ValueError, "keys differ"):
            compare(b, self.ack)

    def test_usb(self):
        for prop, message in (("maximum-speed", "USB speed"), ("dr_mode", "USB role"),
                              ("vdda12-supply", "USB vdda12"), ("reg", "repeater address")):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                n = b.by_compat("qcom,sm8750-dwc3")
                phy = b.ref(n, "phys")
                if prop == "vdda12-supply":
                    b.dt.setprop(phy, prop, bytes(b.dt.getprop(phy, "vdd-supply")))
                elif prop == "reg":
                    b.dt.setprop_u32(b.ref(phy, "phys"), prop, 0xff00)
                else:
                    b.dt.setprop(n, prop, b"x" + bytes(b.dt.getprop(n, prop))[1:])
                compare(b, self.ack)

    def test_usb_repeater_tuning(self):
        for prop in ("tune-usb2-preem", "tune-usb2-amplitude", "tune-usb2-disc-thres",
                     "tune-res-fsdif", "squelch-detector-bp"):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "USB (qcom,|squelch)"):
                b = Board(DTB)
                host = b.by_compat("qcom,sm8750-dwc3")
                node = b.ref(b.ref(host, "phys"), "phys")
                name = "qcom," + prop
                value = bytearray(b.dt.getprop(node, name))
                value[-1] ^= 1
                b.dt.setprop(node, name, bytes(value))
                b.check_usb(self.ack)

    def test_usb_parent_modes(self):
        for prop in ("regulator-initial-mode", "regulator-allowed-modes", "regulator-allow-set-load"):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "USB S3G"):
                b = Board(DTB)
                node = b.only("smpg3", (i for i in b.nodes
                                        if b.prop(i, "regulator-name") == b"vreg_s3g_1p8\0"))
                if prop == "regulator-allow-set-load":
                    b.dt.delprop(node, prop)
                    b.nodes = list(b.walk(0))
                else:
                    value = bytearray(b.dt.getprop(node, prop))
                    value[-1] = 2
                    b.dt.setprop(node, prop, bytes(value))
                compare(b, self.ack)

    def test_ufs(self):
        for prop, message in (("vcc-supply", "vcc rail"), ("vccq-max-microamp", "vccq load"),
                              ("reset-gpios", "reset"), ("regulator-min-microvolt", "vdda-phy")):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, message):
                b = Board(DTB)
                n = b.by_compat("qcom,sm8750-ufshc")
                if prop == "regulator-min-microvolt":
                    n = b.ref(b.ref(n, "phys"), "vdda-phy-supply")
                    b.dt.setprop_u32(n, prop, 880000)
                elif prop == "vcc-supply":
                    b.dt.setprop(n, prop, bytes(b.dt.getprop(n, "vccq-supply")))
                elif prop == "reset-gpios":
                    b.dt.setprop(n, prop, bytes(b.dt.getprop(n, prop))[:-4] + bytes(4))
                else:
                    b.dt.setprop_u32(n, prop, 1200010)
                compare(b, self.ack)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        DTB, MERGED = map(Path, sys.argv[1:])
        del sys.argv[1:]
    unittest.main()
