import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from herps_launcher.port_lock import build_lock, verify_side
from herps_launcher.server_preflight import check_pair


class PortLockTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.make("base", "both")
        self.ui = self.make("panel", "client")
        self.plugin = self.make("events", "server")
        self.paths = [self.ui, self.plugin, self.base]
        self.deps = {"base": {}, "panel": {"base":"1.0"}, "events": {"base":"1.0"}}
        self.lock = build_lock(self.paths, self.deps)

    def make(self, name, side, suffix=""):
        p = self.root / (name+suffix+".hmod")
        api = "0.3" if side=="server" else "0.2"
        with ZipFile(p, "w") as z:
            z.writestr("horizon-mod.toml", f'id="{name}"\nname="{name}"\nversion="1.0"\nside="{side}"\napi="{api}"\n')
            z.writestr("mod.wasm", b"\0asm"+suffix.encode())
        return p

    def test_pair(self):
        lock = json.loads(json.dumps(self.lock))
        self.assertEqual(lock, build_lock(reversed(self.paths), self.deps))
        result = check_pair(lock,[self.ui,self.base],[self.plugin,self.base])
        self.assertEqual(result["shared"],["base"])
        self.assertEqual(result["server"],["base","events"])
        self.assertEqual(result["gameplay"],"unverified")

    def test_different_binary_same_version(self):
        with self.assertRaisesRegex(ValueError,"differs"):
            verify_side(self.lock,[self.make("base","both","changed"),self.plugin],"server")

    def test_dependencies(self):
        for key,dep,version,reason in [
            ("events","panel","1.0","client-only"),("base","events","1.0","server-only"),
            ("panel","missing","1.0","missing"),("panel","base","1","exactly"),
            ("base","base","1.0","cycle")]:
            with self.subTest(reason), self.assertRaisesRegex(ValueError,reason):
                build_lock(self.paths,{**self.deps,key:{dep:version}})

    def test_wrong_sets(self):
        for files in [[self.base],[self.ui,self.base],self.paths,[]]:
            with self.assertRaises(ValueError):
                verify_side(self.lock,files,"server")
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            build_lock(self.paths+[self.base],self.deps)
        with self.assertRaisesRegex(ValueError,"target"):
            verify_side({**self.lock,"game":"1.20.1"},self.paths,"client")
        with self.assertRaisesRegex(ValueError,"converted"):
            build_lock([Path("paper.jar")],{})
