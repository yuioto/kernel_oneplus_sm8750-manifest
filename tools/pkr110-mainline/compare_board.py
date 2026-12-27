#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare the upstream Hummer DTB with the four local merged Sun DTBs."""
import argparse
import struct
from itertools import pairwise
from pathlib import Path

import libfdt

# Physical ADC address, Sun zone name and upstream zone name.
THERMISTORS = {
    0x044: ("sys-therm-0", "xo-thermal"),
    0x144: ("sys-therm-2", "skin-thermal"),
    0x145: ("sys-therm-3", "cam-flash-thermal"),
    0x146: ("sys-therm-4", "wlan-thermal"),
    0x147: ("sys-therm-5", "pa1-thermal"),
    0x148: ("sys-therm-6", "rear-tof-thermal"),
    0x14a: ("sys-therm-7", "pa2-thermal"),
    0x14b: ("pm8550_gpio04_usr", "pm-gpio4-thermal"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Board:
    def __init__(self, path):
        self.path = Path(path)
        self.dt = libfdt.Fdt(self.path.read_bytes())
        self.nodes = list(self.walk(0))

    def walk(self, n):
        if self.prop(n, "status") not in (None, b"ok\0", b"okay\0"):
            return
        yield n
        child = self.dt.first_subnode(n, quiet=(libfdt.NOTFOUND,))
        while child >= 0:
            yield from self.walk(child)
            child = self.dt.next_subnode(child, quiet=(libfdt.NOTFOUND,))

    def prop(self, n, name):
        p = self.dt.getprop(n, name, quiet=(libfdt.NOTFOUND,))
        return bytes(p) if not isinstance(p, int) else None

    def properties(self, n):
        data = {}
        off = self.dt.first_property_offset(n, quiet=(libfdt.NOTFOUND,))
        while off >= 0:
            item = self.dt.get_property_by_offset(off)
            require(item.name not in data, f"duplicate property {item.name}")
            data[item.name] = bytes(item)
            off = self.dt.next_property_offset(off, quiet=(libfdt.NOTFOUND,))
        return data

    def cells(self, n, name):
        val = self.prop(n, name)
        require(val is not None and len(val) % 4 == 0, f"{self.path.name} invalid {name}")
        return struct.unpack(f">{len(val) // 4}I", val)

    def ref(self, n, name):
        dest = self.dt.node_offset_by_phandle(self.cells(n, name)[0])
        require(dest in self.nodes, f"{name} references an unavailable device")
        return dest

    def match(self, n, compatible):
        return compatible.encode() in (self.prop(n, "compatible") or b"").split(b"\0")

    def only(self, name, candidates):
        choices = list(candidates)
        require(len(choices) == 1, f"{self.path.name} has {len(choices)} active {name} nodes")
        return choices[0]

    def ranges(self):
        node = self.dt.path_offset("/reserved-memory")
        for key in ("#address-cells", "#size-cells"):
            require(self.cells(node, key) == (2,), f"review reserved-memory {key}")
        ranges = []
        for n in self.walk(node):
            if self.prop(n, "reg") is None:
                continue
            cells = self.cells(n, "reg")
            require(len(cells) % 4 == 0, "invalid reg")
            for offset in range(0, len(cells), 4):
                a, b, c, d = cells[offset:offset + 4]
                start, size = (a << 32) + b, (c << 32) + d
                if size:
                    ranges.append((start, start + size, self.prop(n, "no-map") is not None))
        return sorted(ranges)

    def clocks(self):
        def freq(name):
            node = self.only(name, (n for n in self.nodes if self.match(n, "fixed-clock")
                                     and self.dt.get_name(n).replace("_", "-") == name))
            return self.cells(node, "clock-frequency")[0]
        return freq("xo-board"), freq("sleep-clk")

    def pmics(self):
        ids = [self.cells(n, "reg") for n in self.nodes if self.match(n, "qcom,spmi-pmic")
               and self.match(self.dt.parent_offset(n), "qcom,spmi-pmic-arb")]
        require(len(set(ids)) == len(ids), f"{self.path.name} duplicate PMIC address")
        return sorted(ids)

    def pmic_monitors(self):
        adc = self.by_compat("qcom,spmi-adc5-gen3")
        pmic = self.dt.parent_offset(adc)
        require(self.cells(pmic, "reg") == (0, 0), "wrong ADC5 provider")
        if self.prop(adc, "interrupts-extended"):
            bus = self.dt.parent_offset(pmic)
            irq = self.cells(adc, "interrupts-extended")
            require(len(irq) == 10 and irq[0] == irq[5] and self.ref(adc, "interrupts-extended") == bus,
                    "wrong ADC5 interrupt parent")
            irq = irq[1:5] + irq[6:]
        else:
            irq = self.cells(adc, "interrupts")
        channels = {}
        for n in self.walk(adc):
            if n == adc:
                continue
            channel, = self.cells(n, "reg")
            if channel & 255 != 3 or self.prop(n, "qcom,adc5-gen4") is not None:
                continue
            require(channel not in channels, f"duplicate ADC5 channel {channel:#x}")
            channels[channel] = self.cells(n, "qcom,pre-scaling")

        zones = {self.ref(n, "thermal-sensors") for n in self.nodes
                 if len(self.prop(n, "thermal-sensors") or b"") == 4}
        alarms = {}
        for n in self.nodes:
            if not self.match(n, "qcom,spmi-temp-alarm"):
                continue
            sid, _ = self.cells(self.dt.parent_offset(n), "reg")
            expected = (sid << 8) | 3
            if expected not in channels:
                continue
            require(n in zones and self.prop(n, "io-channel-names") == b"thermal\0" and
                    self.prop(n, "io-channels") and self.ref(n, "io-channels") == adc and
                    self.cells(n, "io-channels")[1:] == (expected,), f"wrong ADC5 input for PMIC {sid}")
            require(sid not in alarms, f"duplicate ADC5 alarm at PMIC {sid}")
            alarms[sid] = (self.cells(n, "reg"), self.cells(n, "interrupts"))
        require(set(alarms) == {1, 3, 5, 6, 8, 9}, "incomplete PMIC die temperature coverage")
        return self.cells(adc, "reg"), irq, channels, alarms

    def board_inputs(self, *, vendor):
        adc = self.by_compat("qcom,spmi-adc5-gen3")
        require(self.cells(adc, "reg") == (0x9000, 0x9100) and
                self.cells(adc, "#io-channel-cells") == self.cells(adc, "#thermal-sensor-cells") == (1,),
                "incorrect ADC5 register or specifier layout")
        baseline = {0, 1, 3, 0x103, 0x303, 0x503, 0x603, 0x803, 0x903}
        voltage = {0x100, 0x101, 0x18e}
        inputs, gen4, labels = set(), set(), {}
        for n in self.walk(adc):
            if n == adc:
                continue
            addr, = self.cells(n, "reg")
            if self.prop(n, "qcom,adc5-gen4") is not None:
                require(vendor and addr >> 8 == 7, "unexpected Gen4 ADC input")
                gen4.add(addr)
                continue
            require(addr not in inputs, f"duplicate ADC5 input {addr:#x}")
            inputs.add(addr)
            if addr in baseline:
                continue
            if not vendor:
                require(self.dt.get_name(n) == f"channel@{addr:x}", "wrong ADC5 unit address")
            label = self.prop(n, "label")
            require(label and label.endswith(b"\0"), f"unlabelled ADC5 input {addr:#x}")
            labels[addr] = label
            props = {"reg": struct.pack(">I", addr), "label": label,
                     "qcom,pre-scaling": struct.pack(">II", 1, 3 if addr == 0x18e else 1)}
            if addr in THERMISTORS:
                props["qcom,ratiometric"] = b""
                props["qcom,hw-settle-time"] = struct.pack(">I", 200)
                if vendor:
                    props["qcom,adc-tm-type"] = struct.pack(">I", 1)
                else:
                    props["qcom,adc-tm"] = b""
            require(self.properties(n) == props, f"wrong ADC5 properties at {addr:#x}")
        require(inputs == baseline | voltage | THERMISTORS.keys(), "incomplete ADC5 channel inventory")
        zones = {}
        for n in self.nodes:
            if len(self.prop(n, "thermal-sensors") or b"") != 8 or self.ref(n, "thermal-sensors") != adc:
                continue
            _, addr = self.cells(n, "thermal-sensors")
            if addr in gen4:
                continue
            require(addr not in zones, "duplicate ADC5 zone source")
            zones[addr] = self.dt.get_name(n)
            if not vendor:
                require(self.properties(n).keys() == {"thermal-sensors"} and
                        self.dt.first_subnode(n, quiet=(libfdt.NOTFOUND,)) < 0,
                        "unexpected policy on measurement-only ADC5 zone")
        require(zones == {a: names[0 if vendor else 1] for a, names in THERMISTORS.items()},
                "ADC5 board temperature routing differs")
        return labels

    def bases(self, n):
        parent = self.dt.parent_offset(n)
        ac, = self.cells(parent, "#address-cells")
        sc, = self.cells(parent, "#size-cells")
        reg = self.cells(n, "reg")
        require(ac in (1, 2) and sc in (1, 2) and len(reg) % (ac + sc) == 0, "invalid reg layout")
        return tuple(sum(reg[i + j] << (32 * (ac - 1 - j)) for j in range(ac))
                     for i in range(0, len(reg), ac + sc))

    def cpucp(self):
        scmi = self.by_compat("arm,scmi")
        tx, tchan, rx, rchan = self.cells(scmi, "mboxes")
        require(tx == rx and self.prop(scmi, "mbox-names") == b"tx\0rx\0", "wrong CPUCP mailbox")
        memory = []
        for phandle in self.cells(scmi, "shmem"):
            n = self.dt.node_offset_by_phandle(phandle)
            require(n in self.nodes and self.match(n, "arm,scmi-shmem"), "missing SCMI shared memory")
            memory.append((self.bases(self.dt.parent_offset(n)), self.cells(n, "reg")))
        require(len(memory) == 2 and memory[0] != memory[1], "invalid CPUCP memory")
        return self.bases(self.ref(scmi, "mboxes")), (tchan, rchan), memory

    def idle(self, cpu):
        states = []
        if self.prop(cpu, "cpu-idle-states"):
            states.append(self.ref(cpu, "cpu-idle-states"))
        pd = cpu
        for _ in range(3):
            pd = self.ref(pd, "power-domains")
            if self.prop(pd, "domain-idle-states"):
                states.append(self.ref(pd, "domain-idle-states"))
        require(len(states) == len(set(states)) == 3, "missing PSCI state")
        return tuple(tuple(self.cells(n, k) for k in ("arm,psci-suspend-param", "entry-latency-us",
                                                      "exit-latency-us", "min-residency-us")) for n in states)

    def cpus(self):
        scmi = self.by_compat("arm,scmi")
        perf = self.only("SCMI performance protocol", (n for n in self.walk(scmi)
                         if self.prop(n, "reg") and self.cells(n, "reg") == (0x13,)))
        phandle, = self.cells(perf, "phandle")
        topology = {}
        caches = {}
        for n in self.walk(self.dt.path_offset("/cpus/cpu-map")):
            if not self.prop(n, "cpu"):
                continue
            cpu = self.ref(n, "cpu")
            cluster = self.dt.get_name(self.dt.parent_offset(n))
            core = self.dt.get_name(n)
            require(self.prop(cpu, "enable-method") == b"psci\0" and self.cells(cpu, "#cooling-cells") == (2,),
                    "missing PSCI or CPU cooling")
            if self.match(0, "oneplus,hummer"):
                require(self.match(cpu, "qcom,oryon") and self.prop(cpu, "power-domain-names") == b"psci\0perf\0",
                        "wrong Oryon CPU domains")
                provider, group = self.cells(cpu, "power-domains")[1:]
            else:
                provider, group = self.cells(cpu, "clocks")
            require(provider == phandle and cluster == f"cluster{group}", "wrong SCMI performance domain")
            l2 = self.ref(cpu, "next-level-cache")
            require(caches.setdefault(group, l2) == l2, "inconsistent L2 cache")
            topology[cluster, core] = (self.cells(cpu, "reg"), group, self.idle(cpu))
        require(len(topology) == len({e[0] for e in topology.values()}) == 8 and
                len(set(caches.values())) == 2 and sum(e[1] == 0 for e in topology.values()) == 6,
                "expected six plus two Oryon cores")
        return topology

    def tsens(self):
        chips = {n: {} for n in self.nodes if self.match(n, "qcom,tsens-v2")}
        require(len(chips) == 4, "expected four TSENS controllers")
        for zone in self.nodes:
            if not self.prop(zone, "thermal-sensors"):
                continue
            chip = self.ref(zone, "thermal-sensors")
            if chip not in chips:
                continue
            _, channel = self.cells(zone, "thermal-sensors")
            name = self.dt.get_name(zone).removesuffix("-thermal").replace("modem", "mdmss").replace("-", "")
            require(channel not in chips[chip], f"duplicate TSENS channel for {name}")
            chips[chip][channel] = name
        entries = []
        for chip, channels in chips.items():
            count, = self.cells(chip, "#qcom,sensors")
            require(sorted(channels) == list(range(count)), "incomplete TSENS channels")
            require(self.prop(chip, "interrupt-names") == b"uplow\0critical\0", "wrong TSENS interrupt names")
            entries.append((self.bases(chip), self.cells(chip, "interrupts"), [channels[i] for i in range(count)]))
        require(sum(len(e[2]) for e in entries) == 47, "incomplete Sun TSENS coverage")
        return sorted(entries)

    def keys(self):
        data = []
        for kind in ("pwrkey", "resin"):
            compat = f"qcom,pmk8350-{kind}"
            n = self.only(kind, (n for n in self.nodes if self.match(n, compat)))
            data.append((self.cells(n, "linux,code"), self.cells(n, "interrupts")))
        parent = self.dt.parent_offset
        vol = self.only("volume down", (n for n in self.nodes
                        if self.prop(n, "linux,code") == struct.pack(">I", 114)
                        and self.match(parent(n), "gpio-keys")))
        key_pin = self.ref(parent(vol), "pinctrl-0")
        gpio = self.ref(vol, "gpios")
        p = key_pin
        while p and p != gpio:
            p = parent(p)
        require(p == gpio, "GPIO and pin control mismatch")
        for flag in ("input-enable", "bias-pull-up"):
            require(self.prop(key_pin, flag) == b"", f"volume down missing {flag}")
        require(any(self.prop(vol, prop) == b"" for prop in ("wakeup-source", "gpio-key,wakeup")),
                "volume down cannot wake")
        require(self.prop(vol, "linux,can-disable") == b"", "volume down cannot be disabled")
        data.append((self.cells(parent(gpio), "reg"), self.cells(vol, "gpios")[1:],
                     self.cells(vol, "debounce-interval"), self.prop(key_pin, "pins"),
                     self.prop(key_pin, "function"), self.cells(key_pin, "power-source")))
        return data

    def by_compat(self, compatible):
        return self.only(compatible, (n for n in self.nodes if self.match(n, compatible)))

    def resource(self, n):
        p = self.dt.parent_offset(n)
        if resource := self.prop(p, "qcom,resource-name"):
            return resource.rstrip(b"\0").decode()
        name = self.dt.get_name(n)
        for kind, prefix in (("ldo", "ldo"), ("smps", "smp"), ("bob", "bob")):
            if name.startswith(kind):
                pmic = self.prop(p, "qcom,pmic-id").rstrip(b"\0").decode()
                return prefix + pmic + name.removeprefix(kind)
        raise ValueError(f"unknown regulator {name}")

    def limits(self, n):
        return tuple(self.cells(n, f"regulator-{which}-microvolt")[0] for which in ("min", "max"))

    def check_ufs(self, downstream):
        host = self.by_compat("qcom,sm8750-ufshc")
        phy = self.ref(host, "phys")
        original = downstream.by_compat("qcom,ufshc")
        other_phy = downstream.ref(original, "phys")
        for n, ref in ((host, original), (phy, other_phy)):
            require(self.cells(n, "reg")[1:2] == downstream.cells(ref, "reg")[:1],
                    "UFS register address differs")
        require(self.cells(host, "lanes-per-direction") ==
                downstream.cells(original, "lanes-per-direction") ==
                downstream.cells(other_phy, "lanes-per-direction"), "UFS lane count differs")
        require(self.cells(host, "reset-gpios")[1:] == downstream.cells(original, "reset-gpios")[1:],
                "UFS reset differs")
        require(self.match(self.ref(host, "reset-gpios"), "qcom,sm8750-tlmm") and
                downstream.match(downstream.ref(original, "reset-gpios"), "qcom,sun-tlmm"),
                "unexpected reset provider")
        for rail in ("vcc", "vccq", "vdda-phy", "vdda-pll"):
            a, b = (host, original) if rail in ("vcc", "vccq") else (phy, other_phy)
            target, expected = self.ref(a, rail + "-supply"), downstream.ref(b, rail + "-supply")
            require(self.resource(target) == downstream.resource(expected), f"{rail} rail differs")
            minimum, maximum = downstream.limits(expected)
            if rail == "vdda-phy":
                minimum = max(minimum, downstream.cells(b, rail + "-min-microvolt")[0])
            require(self.limits(target) == (minimum, maximum), f"{rail} constraints differ")
            if a == host:
                require(self.cells(a, rail + "-max-microamp") ==
                        downstream.cells(b, rail + "-max-microamp"), f"{rail} load differs")
        vccq = self.ref(host, "vccq-supply")
        parent = self.ref(self.dt.parent_offset(vccq), "vdd-l1-supply")
        original_parent = downstream.ref(original, "qcom,vccq-parent-supply")
        require(self.resource(parent) == downstream.resource(original_parent) and
                self.limits(parent) == downstream.limits(original_parent), "VCCQ parent differs")
        # Parent topology follows the SM8750 QRD. Verify the corresponding Sun rail limits.
        for resource in ("bobb2", "smpd1"):
            self.check_parent(downstream, resource)

    def check_usb(self, downstream):
        host = self.by_compat("qcom,sm8750-dwc3")
        original = downstream.by_compat("snps,dwc3")
        require(self.prop(host, "maximum-speed") == downstream.prop(original, "maximum-speed")
                == b"high-speed\0", "USB speed differs")
        require(self.prop(host, "dr_mode") == b"peripheral\0" and
                self.prop(host, "usb-role-switch") is None, "unexpected USB role control")
        require(self.prop(host, "phy-names") == b"usb2-phy\0" and
                self.prop(host, "qcom,select-utmi-as-pipe-clk") == b"", "unexpected USB PHY")
        phy, ref = self.ref(host, "phys"), downstream.ref(original, "usb-phy")
        require(len(self.cells(host, "phys")) == 1 and self.match(phy, "qcom,sm8750-m31-eusb2-phy"),
                "expected a single M31 PHY")
        for a, b in ((host, original), (phy, ref)):
            address = downstream.cells(b, "reg")[1 if b == original else 0]
            require(self.cells(a, "reg")[1] == address,
                    "USB register address differs")
        repeater = self.ref(phy, "phys")
        other = downstream.ref(ref, "usb-repeater")
        require(self.cells(repeater, "reg") == downstream.cells(other, "reg") and
                self.cells(self.dt.parent_offset(repeater), "reg") ==
                downstream.cells(downstream.dt.parent_offset(other), "reg"),
                "USB repeater address differs")
        seq = downstream.cells(other, "qcom,param-override-seq")
        tune = dict(zip(seq[1::2], seq[::2]))
        require(len(seq) == 12 and set(tune) == {0x51, 0x52, 0x53, 0x54, 0x55, 0x57},
                "review USB override sequence")
        for offset, prop in ((0x51, "qcom,tune-usb2-amplitude"), (0x52, "qcom,tune-res-fsdif"),
                             (0x53, "qcom,tune-usb2-disc-thres"), (0x57, "qcom,tune-usb2-preem")):
            require(self.prop(repeater, prop) == bytes([tune[offset]]), f"USB {prop} differs")
        require(tune[0x54] <= 7 and self.prop(repeater, "qcom,squelch-detector-bp") ==
                struct.pack(">i", 1000 * (tune[0x54] - 6)), "USB squelch differs")
        # The upstream binding has no board override for USB2 slew.
        require(tune[0x55] == 2, "review USB slew")
        for a, b, supply in ((phy, ref, "vdd"), (phy, ref, "vdda12"),
                             (repeater, other, "vdd18"), (repeater, other, "vdd3")):
            n, refnode = self.ref(a, supply + "-supply"), downstream.ref(b, supply + "-supply")
            require(self.resource(n) == downstream.resource(refnode) and
                    self.limits(n) == downstream.limits(refnode), f"USB {supply} differs")
        for resource in ("bobb1", "smpg3"):
            self.check_parent(downstream, resource)
        ldo = self.ref(repeater, "vdd18-supply")
        smps = self.ref(self.dt.parent_offset(ldo), "vdd-l15-supply")
        require(self.resource(smps) == "smpg3" and
                self.cells(smps, "regulator-initial-mode") == (1,) and
                self.prop(smps, "regulator-allow-set-load") == b"" and
                self.cells(smps, "regulator-allowed-modes") == (1, 3),
                "USB S3G requires LPM and HPM")

    def check_parent(self, downstream, resource):
        rpmh = downstream.only(resource, (n for n in downstream.nodes
                               if downstream.prop(n, "qcom,resource-name") ==
                               resource.encode() + b"\0"))
        expected = downstream.only(resource, (n for n in downstream.walk(rpmh)
                                   if downstream.prop(n, "regulator-name")))
        actual = self.only(resource, (n for n in self.nodes if self.prop(n, "regulator-name")
                           and self.dt.get_name(n).startswith(("bob", "smps"))
                           and self.resource(n) == resource))
        require(self.limits(actual) == downstream.limits(expected), f"{resource} limits differ")


def covers(ranges, low, high, nomap):
    for start, stop, protected in ranges:
        if start > low:
            break
        if stop <= low or (nomap and not protected):
            continue
        low = stop
        if low >= high:
            return True
    return False


def compare(upstream, reference):
    actual, original = upstream.ranges(), reference.ranges()
    require(actual and original, "no reserved memory")
    require(covers(actual, 0xfc800000, 0xff300000, True), "splash must be no-map")
    for first, second in pairwise(actual):
        require(first[1] <= second[0], f"overlap at {second[0]:#x}")
    for low, high, nomap in original:
        require(covers(actual, low, high, nomap), f"missing range or no-map {low:#x}..{high:#x}")
    for low, high, _ in actual:
        require(covers(original, low, high, False), f"unexplained range {low:#x}..{high:#x}")
    for name in ("clocks", "pmics", "pmic_monitors", "keys", "cpucp", "cpus"):
        a, b = getattr(upstream, name)(), getattr(reference, name)()
        require(a == b, f"{reference.path.name} {name} differ {a!r} vs {b!r}")
    soc, revision = reference.cells(0, "qcom,msm-id")
    require(soc == 618 and revision in (0x10000, 0x20000), "unexpected Sun revision")
    sensors = reference.tsens()
    if revision == 0x10000:
        # Upstream SM8750 follows Sun v2. Only DSP and DDR moved between revisions.
        moved = sensors[1][2][7:]
        require(moved == ["nsphvx0", "nsphvx1", "nsphvx2", "nsphmx0", "nsphmx1",
                          "nsphmx2", "nsphmx3", "ddr"], "unexpected Sun v1 TSENS assignment")
        del sensors[1][2][7:]
        sensors[3][2].extend(moved)
    require(upstream.tsens() == sensors, "TSENS routing differs")
    require(upstream.board_inputs(vendor=False) == reference.board_inputs(vendor=True),
            "ADC5 board labels differ")
    routing = "Sun v1 differs on eight DSP/DDR inputs" if revision == 0x10000 else "all 47 TSENS inputs match"
    upstream.check_ufs(reference)
    upstream.check_usb(reference)
    print(f"{reference.path.name} matched {len(original)} fixed ranges, "
          f"{len(reference.pmics())} SPMI addresses, six die alarms, three voltages, eight thermistors, "
          f"clock inputs, three keys, "
          f"UFS, USB 2.0, Oryon 6+2, SCMI and idle states. {routing}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", type=Path)
    parser.add_argument("merged", type=Path)
    args = parser.parse_args()
    board = Board(args.dtb)
    require(board.prop(0, "compatible") == b"oneplus,hummer\0qcom,sm8750\0",
            "wrong board compatible")
    for soc in ("sun", "sun-v2"):
        for suffix in ("", "-evb"):
            reference = Board(args.merged / f"{soc}-hummer-24811{suffix}.dtb")
            compare(board, reference)


if __name__ == "__main__":
    main()
