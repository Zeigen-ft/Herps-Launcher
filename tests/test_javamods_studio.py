"""Synthetic source and converted package fixtures. Never execute Java."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from herps_launcher.core import Launcher, digest, pairs
from herps_launcher.javamods.adapter import PortPackAdapter
from herps_launcher.javamods.graph import resolve, match
from herps_launcher.javamods.library import JavaModLibrary
from herps_launcher.javamods.metadata import inspect_jar
from herps_launcher.javamods.targets import install_test_profile, read_review, verify_targets
from tools.make_javamods_fixtures import make_jar


PLUGIN = """name: Lake
version: 1.20
main: demo.Lake
api-version: '1.21'
load: STARTUP
commands:
  wave: {permission: lake.wave}
permissions:
  lake.wave: {default: op}
"""
PAPER = PLUGIN + """dependencies:
  bootstrap:
    Clock: {load: BEFORE}
  server:
    Tide: {required: false, load: AFTER}
"""


def write(path, files):
    with ZipFile(path, "w") as archive:
        for key, value in files.items():
            archive.writestr(key, value)
    return path


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.launcher = Launcher(self.root / "support")
        self.library = JavaModLibrary(self.launcher)
        self.adapter = PortPackAdapter(self.launcher, self.root / "absent")

    def test_plugins_without_backend(self):
        for name, doc in (("plugin.yml", PLUGIN + "depend: [Clock]\nsoftdepend: [Tide]\nloadbefore: [Sky]"),
                          ("paper-plugin.yml", PAPER)):
            jar = write(self.root / "lake.jar", {name: doc})
            entry = self.library.import_jar(jar)
            meta = entry.metadata
            self.assertEqual(meta.version, "1.20")
            self.assertEqual(meta.plugin["api-version"], "1.21")
            self.assertEqual(meta.plugin["commands"]["wave"]["permission"], "lake.wave")
            self.assertIn("lake.wave", meta.plugin["permissions"])
            self.assertEqual(meta.required_dependencies, {"clock": "*"})
            with patch.object(self.adapter, "_run") as run:
                report = self.adapter.port(entry.path)
                run.assert_not_called()
            self.assertEqual(report.status, "Unsupported")
            graph = report.mods[0].metadata.raw["source_graph"]["server"]
            self.assertIn("clock", str(graph["missing"]))
            self.assertIn("tide", str(graph["optional"]))
            self.library.save_report(entry.token, report)
            self.assertFalse(self.library.ports())

    def test_ambiguous_or_unsafe_yaml(self):
        for extra in ("Name: duplicate", "depend: [Clock, clock]", "x: &x [*x]", "x: !!python/object:os {}",
                      "x: " + "[" * 50 + "]" * 50, "x: [", "x: " + "a" * (1 << 20)):
            with self.subTest(extra=extra[:30]), self.assertRaises(ValueError):
                self.library.import_jar(write(self.root / "bad.jar", {"plugin.yml": PLUGIN + extra}))
        with self.assertRaises(ValueError):
            self.library.import_jar(write(self.root / "bad.jar", {"plugin.yml": PLUGIN, "paper-plugin.yml": PAPER}))

    def test_fabric_graph_without_backend(self):
        deps = self.root / "deps"
        child = make_jar(deps / "child.jar", mod_id="child", version="2.1+test", depends={"demo": "*", "lost": "*"})
        jar = write(self.root / "root.jar", {"fabric.mod.json": json.dumps(dict(
            id="demo", version="1", depends={"child": ["~2.1", "3"], "minecraft": "26.3"},
            suggests={"extra": "*"}, breaks={"child": ">=2"})),
            "EventRenderer.class": b"Registry Listener"})
        report = self.adapter.check(jar, deps)
        self.assertEqual(report.raw_evidence["dependency_files"]["child"]["sha256"], digest(child))
        meta = report.mods[0].metadata
        graph = meta.raw["source_graph"]["client"]
        for group in ("cyclic", "missing", "optional", "conflicting", "resolved"):
            self.assertTrue(graph[group], group)
        for category in ("events", "renderers", "registries"):
            self.assertIn("EventRenderer.class", meta.features[category])
        self.assertIsNone(match("fabric", "snapshot", ">=2"))
        self.assertTrue(match("fabric", "2.1+test", "^2.0"))
        self.assertFalse(match("fabric", "3", "^2.0"))

    def test_nested_and_duplicate_id(self):
        child = make_jar(self.root / "child.jar", mod_id="child", depends={"lost": "*"})
        jar = write(self.root / "root.jar", {"fabric.mod.json": json.dumps(dict(
            id="demo", version="1", jars=[{"file": "child.jar"}], depends={"child": "*"})),
            "child.jar": child.read_bytes()})
        root = inspect_jar(jar)
        self.assertEqual(root.nested[0].sha256, digest(child))
        self.assertIn("lost", str(resolve(root, {}, "client")[0]["missing"]))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            resolve(root, {"child": inspect_jar(child)}, "client")

    def test_maven_sides_ranges_and_exclusions(self):
        for loader in ("forge", "neoforge"):
            key = "META-INF/" + ("neoforge." if loader == "neoforge" else "") + "mods.toml"
            jar = write(self.root / "root.jar", {key: """[[mods]]
modId="demo"
version="1"
[[dependencies.demo]]
modId="other"
versionRange="[1,3)"
type="incompatible"
side="SERVER"
[[dependencies.demo]]
modId="extra"
mandatory=false
versionRange="[2]"
[[dependencies.demo]]
modId="minecraft"
versionRange="1.20.1"
"""})
            meta = inspect_jar(jar)
            other = inspect_jar(make_jar(self.root / "other.jar", mod_id="other", loader=loader))
            for side in ("client", "server"):
                graph, errors = resolve(meta, {"other": other}, side)
                self.assertEqual(bool(graph["conflicting"]), side == "server")
                self.assertTrue(graph["optional"])
                self.assertTrue(graph["recommended"])
                self.assertNotIn("version_mismatch", [e.code for e in errors])
            self.assertTrue(match(loader, "3", "(,1],[3,)"))
            self.assertFalse(match(loader, "2", "[1,2)"))

    def test_supplied_source_requirements_round_trip_as_synthetic_descriptors(self):
        path = Path(__file__).resolve().parents[1] / "docs/porting/source-requirements.json"
        for row in json.loads(path.read_text(encoding="utf-8")):
            with self.subTest(source=row["id"]):
                jar = make_jar(self.root / "source.jar", mod_id=row["id"], version=row["version"],
                               loader=row["loader"], depends=row["required"])
                meta = inspect_jar(jar)
                self.assertEqual(meta.required_dependencies, row["required"])
                self.assertEqual(meta.sha256, digest(jar))
                self.assertNotEqual(meta.sha256, row["sha256"])

    def test_server_source_is_never_client_data(self):
        jar = write(self.root / "server.jar", {"fabric.mod.json": json.dumps(
            dict(id="server", version="1", environment="server", depends={"minecraft": "*"}))})
        report = self.adapter.port(jar)
        self.assertIn("wrong_side", [d.code for d in report.mods[0].diagnostics])
        self.assertIsNone(report.mods[0].port_path)

    def test_size_limit(self):
        jar = self.root / "large.jar"
        with jar.open("wb") as out:
            out.truncate((512 << 20) + 1)
        with self.assertRaisesRegex(ValueError, "512 MiB"):
            self.library.import_jar(jar)


class TargetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.launcher = Launcher(self.root / "support")
        self.client = self.root / "client"
        self.client.mkdir()
        self.path = write(self.client / "lake.hmod", {
            "horizon-mod.toml": 'id="lake"\nversion="1"\nname="Lake"\napi="0.2"\nside="client"',
            "mod.wasm": b"\0asm"})
        mapping = self.root / "review.json"
        mapping.write_text('{"lake":{}}')
        self.lock = read_review(mapping, self.client)
        self.args = (self.launcher, self.lock, self.client, None)

    def test_new_disabled_profile_only(self):
        with self.assertRaisesRegex(ValueError, "review"):
            install_test_profile(*self.args)
        with patch.object(self.launcher, "installation"):
            name = install_test_profile(*self.args, reviewed=True)
        self.assertEqual(self.launcher.config["profile"], "default")
        game = self.launcher.state / "profiles" / name
        self.assertEqual(pairs(game / "horizon-mods.txt")["mod.lake"], "false")
        self.assertEqual(digest(game / "horizon-mods/lake.hmod"), digest(self.path))
        self.assertEqual(Launcher(self.launcher.support).config["profiles"][-1], name)

    def test_wrong_engine_side_and_drift(self):
        with self.assertRaises(ValueError):
            verify_targets(*self.args)
        with patch.object(self.launcher, "installation"):
            with self.assertRaises(ValueError):
                verify_targets(*self.args[:3], self.client)
            verify_targets(*self.args)
            with ZipFile(self.path, "a") as archive:
                archive.writestr("changed", "yes")
            with self.assertRaisesRegex(ValueError, "differs"):
                install_test_profile(*self.args, reviewed=True)
        self.assertEqual(self.launcher.config["profiles"], ["default"])

    def test_rollback_after_copy(self):
        with patch.object(self.launcher, "installation"), patch(
                "herps_launcher.javamods.targets.verify_side", side_effect=ValueError("changed")):
            with self.assertRaisesRegex(ValueError, "changed"):
                install_test_profile(*self.args, reviewed=True)
        self.assertFalse(list((self.launcher.state / "profiles").iterdir()))

    def test_no_jar_or_unresolved_targets(self):
        mapping = self.root / "review.json"
        for text in ('{"lake":{"lost":"1"}}', '{"lake":{},"lake":{}}'):
            mapping.write_text(text)
            with self.assertRaises(ValueError):
                read_review(mapping, self.client)
        make_jar(self.client / "demo.jar")
        with self.assertRaisesRegex(ValueError, "converted"):
            verify_targets(*self.args)
