"""Run: ARKOS_BOOT=/path/to/BOOT python3 -m unittest discover tests
Needs a copy of an ArkOS4Clone BOOT drive, which this repo does not include."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import r36s_probe as rp
from fdt import Tree

SRC = os.environ.get("ARKOS_BOOT")


def dump(t):
    d = {"/".join(x.name for x in up + (n,)): dict(n.props) for n, up in t.root.walk()}
    for k, v in d.items():  # pin groups are sets: order does not matter
        if k.endswith("/btn-pins"):
            r = v["rockchip,pins"]
            v["rockchip,pins"] = sorted(r[i:i + 16] for i in range(0, len(r), 16))
    return d


@unittest.skipUnless(SRC, "set ARKOS_BOOT")
class Probe(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.b = self.d / "BOOT"
        shutil.copytree(SRC, self.b)
        (self.b / "firstboot.sh").write_text("#!/bin/bash\necho normal\n")
        self.addCleanup(shutil.rmtree, self.d)

    def run_cmd(self, *a):
        sys.argv = ["x", a[0], str(self.b)] + [str(x) for x in a[1:]]
        rp.main()

    def test_roundtrip(self):
        for f in self.b.glob("consoles/*/*.dtb"):
            t = Tree(f.read_bytes())
            self.assertEqual(dump(t), dump(Tree(t.bytes())))

    def test_whole_flow(self):
        self.run_cmd("screen")
        rows = (self.b / "_try/list.txt").read_text().splitlines()
        num = int([r for r in rows if "sauce panel2" in r][0][:2])
        self.run_cmd("skip")
        self.run_cmd("pick", num)
        self.assertIn("echo normal", (self.b / "firstboot.sh").read_text())
        self.assertIn("sauce-panel2", (self.b / "boot.ini").read_text())
        self.assertEqual(len(list(self.b.glob("*.dtb"))), 1)

        elf = self.d / "finder"
        elf.write_bytes(b"\x7fELF" + b"\0" * 14 + b"\xb7\0")
        self.run_cmd("buttons", "--finder", elf)
        self.assertIn("pinfinder.dtb", (self.b / "boot.ini").read_text())
        self.assertIn("echo normal", (self.b / "_find/normal/firstboot.sh").read_text())
        t = Tree((self.b / "pinfinder.dtb").read_bytes())
        names = {c.name for c in t.root.children if c.name.startswith("pf-")}
        m = json.loads((HERE / "profiles/wuds-game-master-r36s.json").read_text())
        for b, p in list(m["buttons"].values()) + list(m["volume"].values()):
            self.assertIn("pf-%d-%d" % (b, p), names)
        # never touch the memory card, power chip bus or panel pins
        for bad in ("pf-1-30", "pf-1-26", "pf-0-8", "pf-0-9", "pf-3-16", "pf-1-18"):
            self.assertNotIn(bad, names)

        (self.b / "_find/result.txt").write_text("BTN DPAD-UP = pf-1-12\nBTN VOL-UP = pf-2-0\nBTN BTN-A = NONE\n")
        out = self.d / "m.json"
        self.run_cmd("read", "--out", out)
        self.assertEqual(json.loads(out.read_text()), {"buttons": {"DPAD-UP": [1, 12]}, "volume": {"VOL-UP": [2, 0]}})

    def test_wuds_map(self):
        self.run_cmd("apply", HERE / "profiles/wuds-game-master-r36s.json")
        got = Tree((self.b / "rk3326-r36s-sauce-panel2-linux.dtb").read_bytes())
        ref = os.environ.get("WUDS_REF")
        if ref:
            self.assertEqual(dump(got), dump(Tree(Path(ref).read_bytes())))


if __name__ == "__main__":
    unittest.main()
