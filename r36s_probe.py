#!/usr/bin/env python3
"""Find the screen and button wiring of an unknown R36S-style handheld.

Works on the BOOT partition of a card flashed with ArkOS4Clone.
Needs Python 3 and nothing else (plus one compiled helper for the button step).
"""
import argparse, json, math, os, re, shutil, struct, sys, wave
from pathlib import Path

from fdt import Tree

HERE = Path(__file__).resolve().parent
KERNEL, LOGO = "consoles/kernel/arkos4clone_fix/Image", "consoles/logo/480P/logo.bmp"
# 640x480 profiles, one per distinct panel setup.
PROFILES = ["clone type2 panel1", "clone type2 panel2", "clone type1 panel1", "clone type1 panel2",
            "clone type1 panel3", "clone type1 panel4", "clone type1 panel6", "clone type1 panel7",
            "sauce panel2", "sauce panel1", "sauce panel3", "sauce panel4", "sauce panel5",
            "origin panel4 type1", "origin panel4 type2", "origin panel3", "origin panel1",
            "origin panel2", "origin panel0", "rg36"]
QUIET = "quiet splash plymouth.ignore-serial-consoles"
LOUD = "loglevel=7 ignore_loglevel plymouth.enable=0 panic=15 console=tty0"
DTB_LINE = re.compile(r"(\$\{dtb_loadaddr\}\s+)(\S+\.dtb)")


def die(msg):
    sys.exit("error: " + msg)


def tone(path, parts):
    data = b"".join(
        struct.pack("<hh", *[int(22000 * min(1, i / 300, (int(44100 * s) - i) / 300)
                                 * math.sin(2 * math.pi * f * i / 44100))] * 2)
        for f, s in parts for i in range(int(44100 * s)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(data)


def profile(boot, name):
    d = boot / "consoles" / name
    dtbs = sorted(x for x in d.glob("*.dtb") if not x.name.startswith("._")) if d.is_dir() else []
    return (d / "boot.ini", dtbs[0]) if dtbs and (d / "boot.ini").exists() else None


def save_startup(boot):
    """Keep the real firstboot.sh once, before we ever replace it."""
    keep = boot / "_probe/original/firstboot.sh"
    if not keep.exists():
        if not (boot / "firstboot.sh").exists():
            die("no firstboot.sh here. Is this the BOOT drive of an ArkOS4Clone card?")
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(boot / "firstboot.sh", keep)
    return keep


def current_dtb(boot):
    m = DTB_LINE.search((boot / "boot.ini").read_text())
    if not m:
        die("boot.ini does not name a .dtb file")
    return boot / m[2]


def loud(text):
    return text.replace(QUIET, LOUD)


def cmd_screen(boot, _):
    save_startup(boot)
    t = boot / "_try"
    if t.exists():
        shutil.rmtree(t)
    t.mkdir()
    rows = []
    for name in PROFILES:
        p = profile(boot, name)
        if not p:
            print("  (skipping %s: not on this card)" % name)
            continue
        num = "%02d" % (len(rows) + 1)
        (t / num).mkdir()
        shutil.copyfile(p[1], t / num / p[1].name)
        (t / num / "boot.ini").write_text(loud(p[0].read_text()), newline="\n")
        rows.append("%s|%s|%s" % (num, name, p[1].name))
    if not rows:
        die("no profiles found under consoles/")
    (t / "list.txt").write_text("\n".join(rows) + "\n", newline="\n")
    (t / "current").write_text("01\n", newline="\n")
    tone(t / "start.wav", [(880, .5), (0, .2)])
    tone(t / "next.wav", [(1200, .18), (0, .12), (1200, .18), (0, .2)])
    for f in (t / "01").iterdir():
        shutil.copyfile(f, boot / f.name)
    shutil.copyfile(boot / KERNEL, boot / "Image")
    shutil.copyfile(boot / LOGO, boot / "logo.bmp")
    shutil.copyfile(HERE / "device/screen-test.sh", boot / "firstboot.sh")
    print("Ready: %d screens to try. Eject the card and start the handheld on its charger." % len(rows))


def cmd_skip(boot, _):
    t = boot / "_try"
    nxt = "%02d" % (int((t / "current").read_text()) + 1)
    if not (t / nxt).is_dir():
        die("that was the last one")
    for f in (t / nxt).iterdir():
        shutil.copyfile(f, boot / f.name)
    (t / "current").write_text(nxt + "\n", newline="\n")
    print("Skipped. The next start tries number", nxt)


def cmd_pick(boot, a):
    row = [r.split("|") for r in (boot / "_try/list.txt").read_text().splitlines()
           if int(r.split("|")[0]) == a.number]
    if not row:
        die("no such number")
    num, name, dtb = row[0]
    for r in (boot / "_try/list.txt").read_text().splitlines():
        old = boot / r.split("|")[2]
        if old.exists():
            old.unlink()
    for f in (boot / "_try" / num).iterdir():
        shutil.copyfile(f, boot / f.name)
    shutil.copyfile(save_startup(boot), boot / "firstboot.sh")
    print("Using '%s' (%s). Normal startup is back." % (name, dtb))


def banks(root):
    pc = root.child("pinctrl")
    got = {}
    for c in pc.children:
        m = re.match(r"gpio(\d)@", c.name)
        if m:
            got[int(m[1])] = c.cells("phandle")[0]
    return pc, got


def pins_in_use(root, ignore):
    """Pins claimed by enabled hardware, so the finder leaves them alone."""
    pc, bank = banks(root)
    back = {v: k for k, v in bank.items()}
    groups = {}
    for g, _ in pc.walk():
        c = g.cells("rockchip,pins")
        if c and "phandle" in g.props:
            groups[g.cells("phandle")[0]] = [(c[i], c[i + 1]) for i in range(0, len(c) - 3, 4)]
    used = set()
    for n, up in root.walk():
        chain = up + (n,)
        if any(x.text("status") not in ("", "ok", "okay") for x in chain) or ignore in chain:
            continue
        for k in n.props:
            if re.match(r"pinctrl-\d+$", k):
                for ph in n.cells(k):
                    used.update(groups.get(ph, []))
            elif re.search(r"gpios?$", k):
                c = n.cells(k)
                used.update((back[c[i]], c[i + 1]) for i in range(0, len(c) - 2, 3) if c[i] in back)
    return used


def finder_tree(data):
    t = Tree(data)
    r = t.root
    joy = r.child("odroidgo3-joypad")
    if not joy:
        die("this profile has no odroidgo3-joypad node")
    used = pins_in_use(r, joy)
    want = [(0, i) for i in (5, 11, 12, 13, 14, 17, 20, 21)] + [(1, i) for i in range(20)] + \
           [(2, i) for i in range(17)] + [(3, i) for i in range(32)]
    # 1.18 / 3.16: common panel enable / reset. 2.12, 2.14: debug serial. 3.20-3.23: amp, volume, charger.
    keep_off = {(1, 18), (3, 16), (2, 12), (2, 14), (3, 20), (3, 21), (3, 22), (3, 23)}
    pc, bank = banks(r)
    up = pc.child("pcfg-pull-up").cells("phandle")[0]
    ph = max(n.cells("phandle")[0] for n, _ in r.walk() if "phandle" in n.props) + 0x100
    grp = pc.add("pinfinder")
    todo = [x for x in want if x not in used and x not in keep_off]
    for i, (b, p) in enumerate(todo):
        name = "pf-%d-%d" % (b, p)
        grp.add(name, **{"rockchip,pins": [b, p, 0, up], "phandle": ph + i})
        n = r.add(name, **{"compatible": "gpio-keys", "pinctrl-names": "default", "pinctrl-0": ph + i})
        n.add("key", **{"label": name, "gpios": [bank[b], p, 1], "linux,code": 0x100 + i,
                        "debounce-interval": 10})
    joy.set("status", "disabled")
    return t.bytes(), len(todo)


def cmd_buttons(boot, a):
    helper = Path(a.finder)
    if not helper.exists():
        die("build the helper first (see README): " + str(helper))
    h = helper.read_bytes()[:20]
    if h[:4] != b"\x7fELF" or h[18:20] != b"\xb7\x00":
        die("the helper must be built for 64-bit ARM Linux")
    keep = save_startup(boot)
    dtb = current_dtb(boot)
    if dtb.name == "pinfinder.dtb":
        die("the button test is already installed")
    f = boot / "_find"
    if f.exists():
        shutil.rmtree(f)
    (f / "normal").mkdir(parents=True)
    ini = (boot / "boot.ini").read_text()
    (f / "normal/boot.ini").write_text(ini, newline="\n")
    now = boot / "firstboot.sh"
    ours = {(HERE / "device" / x).read_bytes() for x in ("screen-test.sh", "button-finder.sh")}
    shutil.copyfile(keep if now.read_bytes() in ours else now, f / "normal/firstboot.sh")
    shutil.copyfile(helper, f / "finder")
    shutil.copyfile(HERE / "device/button-finder.sh", f / "finder.sh")
    tone(f / "start.wav", [(880, .5), (0, .2)])
    data, count = finder_tree(dtb.read_bytes())
    (boot / "pinfinder.dtb").write_bytes(data)
    (boot / "boot.ini").write_text(DTB_LINE.sub(r"\1pinfinder.dtb", loud(ini)), newline="\n")
    shutil.copyfile(HERE / "device/button-finder.sh", now)
    print("Ready: watching %d free pins. Eject the card and start the handheld." % count)


def cmd_read(boot, a):
    txt = (boot / "_find/result.txt").read_text()
    got = dict(re.findall(r"^BTN (\S+) = pf-(\S+)$", txt, re.M))
    got = {k: [int(x) for x in v.split("-")] for k, v in got.items()}
    missing = re.findall(r"^BTN (\S+) = NONE", txt, re.M)
    vol = {k: got.pop(k) for k in ("VOL-UP", "VOL-DOWN") if k in got}
    Path(a.out).write_text(json.dumps({"buttons": got, "volume": vol}, indent=2) + "\n")
    print("Found %d. Missing: %s. Saved to %s" % (len(got) + len(vol), ", ".join(missing) or "none", a.out))


def apply_map(data, m):
    t = Tree(data)
    r = t.root
    pc, bank = banks(r)
    joy, keys = r.child("odroidgo3-joypad"), r.child("odroidgo3-keys")
    pins, left = [], dict(m["buttons"])
    for sw in joy.children:
        label = sw.text("label").replace("GPIO ", "")
        if label in left:
            b, p = left.pop(label)
            sw.set("gpios", [bank[b], p, 1])
            pins.append((b, p))
    if left:
        die("base profile has no entry for: " + ", ".join(left))
    for k, (b, p) in m.get("stick_select", {}).items():
        joy.set("amux-%s-gpios" % k, [bank[b], p, 1])
    if m.get("default_stick_order"):
        joy.props.pop("amux-channel-mapping", None)
    for k, node in (("VOL-UP", "button-vol-up"), ("VOL-DOWN", "button-vol-down")):
        if k in m.get("volume", {}):
            b, p = m["volume"][k]
            keys.child(node).set("gpios", [bank[b], p, 1])
            pins.append((b, p))
    up = pc.child("pcfg-pull-up").cells("phandle")[0]
    for g, _ in pc.walk():
        if g.name == "btn-pins":
            g.set("rockchip,pins", [x for b, p in pins for x in (b, p, 0, up)])
    if "charger_detect" in m:
        b, p = m["charger_detect"]
        for n, _ in r.walk():
            if "dc_det_gpio" in n.props:
                n.set("dc_det_gpio", [bank[b], p, 0])
    if "light" in m:
        led, (b, p) = r.child("arkos4clone-leds"), m["light"]["pin"]
        led.props.pop("led-red", None)
        led.props.pop("led-blue", None)
        led.set("led-gpio", [bank[b], p, 0])
        led.set("led-high-color", m["light"]["high"])
        led.set("led-low-color", m["light"]["low"])
    return t.bytes()


def cmd_apply(boot, a):
    m = json.loads(Path(a.map).read_text())
    if m.get("base"):
        p = profile(boot, m["base"])
        if not p:
            die("profile '%s' is not on this card" % m["base"])
        (boot / "boot.ini").write_text(loud(p[0].read_text()), newline="\n")
        dtb, src = boot / p[1].name, p[1].read_bytes()
        for need, dst in ((KERNEL, "Image"), (LOGO, "logo.bmp")):
            shutil.copyfile(boot / need, boot / dst)
    else:
        dtb = current_dtb(boot)
        src = dtb.read_bytes()
    dtb.write_bytes(apply_map(src, m))
    print("Applied %s to %s" % (a.map, dtb.name))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, text in (("screen", cmd_screen, "install the screen test"),
                           ("skip", cmd_skip, "skip a screen that froze"),
                           ("pick", cmd_pick, "keep the screen number that worked"),
                           ("buttons", cmd_buttons, "install the button test"),
                           ("read", cmd_read, "read the button test results"),
                           ("apply", cmd_apply, "apply a button map")):
        s = sub.add_parser(name, help=text)
        s.add_argument("boot", type=Path, help="the BOOT drive, e.g. /Volumes/BOOT")
        s.set_defaults(fn=fn)
        if name == "pick":
            s.add_argument("number", type=int)
        if name == "buttons":
            s.add_argument("--finder", default=str(HERE / "build/finder"))
        if name == "read":
            s.add_argument("--out", default="my-buttons.json")
        if name == "apply":
            s.add_argument("map")
    a = ap.parse_args()
    if not (a.boot / "consoles").is_dir():
        die("%s has no consoles folder. Is it the BOOT drive of an ArkOS4Clone card?" % a.boot)
    a.fn(a.boot, a)


if __name__ == "__main__":
    main()
