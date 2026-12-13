"""Launcher integration tests run with owned fixtures, no Minecraft assets/accounts."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from herps_launcher.core import (Launcher, Installation, REVISION, archive, build_native,
    digest, find_cargo, inspect_mod, json_write, pairs, server_address, stage_native_mod, stage_native_source, support_dir, target, update_pairs)


def pack(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            # Keep deliberately unsafe names raw: Windows ZipInfo construction
            # otherwise normalizes backslashes before the fixture is written.
            info.filename = name
            z.writestr(info, data)
    return path


def runtime(path, id="demo"):
    return pack(path, {"horizon-mod.toml": f'id="{id}"\nname="Demo"\nversion="1"\napi="0.1"\n', "mod.wasm": b"\0asm\x0d\0\x01\0"})


def native(path, revision=REVISION):
    return pack(path, {"horizon-native.json": json.dumps({"schema": 1, "id": "native_demo", "version": "1", "game": "26.3", "horizon": revision, "mixins": "b" * 40}),
                       "mixins/native_demo/horizon-mixin.toml": f'[mod]\nid="native_demo"\nversion="1"\n[compatibility]\nhorizon_revision="{revision}"\n',
                       "mixins/native_demo/hook.rs": "// owned test source\n"})


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.launcher = Launcher(self.root / "support")

    def test_felled_preset_prefers_existing_game_then_bundled_fix3(self):
        from herps_launcher import desktop
        bundled = self.root / "felled/Herspers-Minecraft"
        local = self.root / "Programs/Herps Felled/Herps Launcher/game/Herspers-Minecraft"
        bundled.mkdir(parents=True)
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root)), \
             patch.object(desktop.sys, "frozen", True, create=True), \
             patch.object(desktop.sys, "executable", str(self.root / "Herps Launcher.exe")):
            self.assertEqual(desktop.felled_path(), bundled)
            local.mkdir(parents=True)
            self.assertEqual(desktop.felled_path(), local)

    def test_switch_records_previous_source_and_keeps_server(self):
        old = {"world": "unchanged", "port": 25565}
        self.launcher.config.update(installation="original", native_source="src", performance_server=old)
        self.launcher.switch_installation(Installation(self.root, self.root, self.root, {}), "new-src")
        self.launcher.switch_installation(Installation(self.root, self.root, self.root, {}), "edited-src")
        saved = Launcher(self.launcher.support).config
        self.assertEqual(saved["previous_installation"], "original")
        self.assertEqual(saved["previous_source"], "src")
        self.assertEqual(saved["native_source"], "edited-src")
        self.assertEqual(saved["performance_server"], old)

    def test_clone_does_not_copy_worlds_or_replace_removed_profile(self):
        self.launcher.save_graphics(1280, 720, 16, "auto")
        (self.launcher.game / "saves").mkdir()
        self.launcher.clone_settings("clone")
        self.assertEqual(pairs(self.launcher.game / "options.txt")["renderDistance"], "16")
        self.assertFalse((self.launcher.game / "saves").exists())
        self.launcher.config["profile"] = "default"
        self.launcher.config["profiles"].remove("clone")
        with self.assertRaises(FileExistsError):
            self.launcher.clone_settings("clone")

    def test_private_name_survives_restart_and_both_join_paths(self):
        installation = self.fixture_install()
        self.launcher.save_player_name("CJ_Corto")
        reopened = Launcher(self.launcher.support)
        with patch.object(reopened, "installation", return_value=installation):
            home = reopened.command()
            self.assertNotIn("--name", home)
            self.assertNotIn("--server", home)
            self.assertEqual(reopened.command("100.80.1.1:25565")[-4:],
                             ["--server", "100.80.1.1:25565", "--name", "CJ_Corto"])
            self.assertEqual(reopened.command("100.80.1.1:25565", "Other_1")[-1], "Other_1")
        for invalid in ("", "ab", "a" * 17, "CJ Corto", "éCJ", " CJ_Corto", "CJ_Corto\n"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                reopened.save_player_name(invalid)
        self.assertEqual(Launcher(self.launcher.support).config["player_name"], "CJ_Corto")

    @unittest.skipIf(os.name == "nt", "Owned POSIX child fixture")
    def test_home_child_gets_menu_name_without_changing_world_owner(self):
        install = self.fixture_install()
        binary = install.binary("horizon-client")
        binary.write_text('#!/bin/sh\nprintf "menu=%s\\n" "$HERPS_PRIVATE_PLAYER_NAME"\nprintf "%s\\n" "$@"\n')
        self.launcher.save_player_name("CJ_Corto")
        with patch.object(self.launcher, "installation", return_value=install):
            self.launcher.launch()
            self.launcher.child.wait(timeout=5)
            self.assertEqual(self.launcher.poll(), 0)
            lines = Path(self.launcher.session["log"]).read_text().splitlines()
        self.assertIn("menu=CJ_Corto", lines)
        self.assertNotIn("--name", lines)

    def test_switch_pairs_matching_source_without_overriding_compatible_custom_path(self):
        game = self.root / "game/Herspers-Minecraft"
        engine = {"prepared_tree_sha256": "new", "patches_sha256": "current"}
        install = Installation(game, game / "bin", game, {"engine_source": engine})
        old = self.root / "custom"
        bundled = self.root / "engine-source"
        stamp = {"upstream": {"commit": REVISION}, "tree_sha256": "new", "patches_sha256": "current"}
        json_write(old / ".herspers-prepared.json", dict(stamp, patches_sha256="old"))
        json_write(bundled / ".herspers-prepared.json", dict(stamp, tree_sha256="other"))
        self.assertEqual(install.matching_native_source(str(old)), str(old))
        json_write(bundled / ".herspers-prepared.json", stamp)
        self.assertEqual(install.matching_native_source(str(old)), str(bundled))
        self.assertEqual(install.matching_native_source(""), str(bundled))
        json_write(old / ".herspers-prepared.json", stamp)
        self.assertEqual(install.matching_native_source(str(old)), str(old))

    def test_platform_paths_and_targets(self):
        self.assertEqual(support_dir("Windows", self.root, {"LOCALAPPDATA": "C:/Local"}), Path("C:/Local/Herspers Minecraft"))
        self.assertEqual(support_dir("Darwin", self.root), self.root / "Library/Application Support/Herspers Minecraft")
        with self.assertRaises(ValueError):
            support_dir("Windows", self.root, {})
        self.assertEqual(target("Darwin", "arm64"), "aarch64-apple-darwin")
        self.assertEqual(target("Darwin", "x86_64"), "x86_64-apple-darwin")
        self.assertEqual(target("Windows", "AMD64"), "x86_64-pc-windows-msvc")
        with self.assertRaises(ValueError):
            target("Windows", "arm64")

    def test_optimized_package_targets_only_the_selected_world(self):
        package = self.root / "Optimized Host"
        package.mkdir()
        (package / "OPTIMIZED-SERVER.txt").touch()
        exe = package / "Herspers-Minecraft.exe"
        exe.touch()
        world = self.root / "server copy" / "my world"
        world.mkdir(parents=True)
        (world / "level.dat").write_bytes(b"fixture")
        props = world.parent / "server.properties"
        props.write_text("level-name=my world\n")
        (self.launcher.support / "resources/26.3").mkdir(parents=True)
        self.launcher.set_performance_server(package, world, 25569)
        with (
            patch("herps_launcher.core.platform.system", return_value="Windows"),
            patch("herps_launcher.core.tailscale", return_value={"connected": True, "ips": ["100.80.12.34"]}),
            patch.object(Installation, "inspect") as inspect,
            patch("herps_launcher.core.socket.socket"),
            patch("herps_launcher.core.subprocess.Popen") as popen,
        ):
            props.write_text("level-name=another\n")
            with self.assertRaisesRegex(ValueError, "level-name"):
                self.launcher.launch_performance_server()
            popen.assert_not_called()
            props.write_text("level-name=my world\n")
            self.assertEqual(self.launcher.launch_performance_server(), "100.80.12.34:25569")
            inspect.assert_called_once_with(package.resolve())
            self.assertEqual(popen.call_args.args[0], [str(exe.resolve()), "--host-tailscale",
                             "--server-dir", str(world.parent.resolve()), "--port", "25569"])

    def test_performance_host_reopens_the_saved_world_on_tailscale(self):
        checkout = self.root / "source checkout"
        entry = checkout / "scripts/perf-server/profile.py"
        entry.parent.mkdir(parents=True)
        entry.touch()
        binary = checkout / ".cache/perf-target/release/horizon-client.exe"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"owned test binary fixture")
        world = self.root / "server copy" / "old-world"
        world.mkdir(parents=True)
        (world / "level.dat").touch()
        properties = world.parent / "server.properties"
        properties.write_text("online-mode=false\n", encoding="ascii")
        (self.launcher.support / "resources/26.3").mkdir(parents=True)

        with (
            patch("herps_launcher.core.platform.system", return_value="Windows"),
            patch("herps_launcher.core.tailscale", return_value={"connected": False, "ips": None}) as tailscale,
            patch("herps_launcher.core.socket.socket") as socket,
            patch("herps_launcher.core.subprocess.Popen") as popen,
        ):
            self.launcher.set_performance_server(checkout, world, 25565)
            launcher = Launcher(self.launcher.support)
            with self.assertRaisesRegex(ValueError, "Build the Herps performance server"):
                launcher.launch_performance_server()
            binary.write_bytes(b"owned fixture\0HERPS_PERF_BIND\0")
            with self.assertRaisesRegex(ValueError, "Connect Tailscale"):
                launcher.launch_performance_server()
            popen.assert_not_called()

            tailscale.return_value = {"connected": True, "ips": ["fd7a:115c:a1e0::1", "100.80.12.34"]}
            bind = socket.return_value.__enter__.return_value.bind
            bind.side_effect = OSError("in use")
            with self.assertRaisesRegex(ValueError, "choose a free port"):
                launcher.launch_performance_server()
            popen.assert_not_called()
            bind.side_effect = None
            self.assertEqual(launcher.launch_performance_server(), "100.80.12.34:25565")
            args = popen.call_args.args[0]
            self.assertEqual(args[0], str(binary.resolve()))
            self.assertEqual(args[args.index("--world") + 1], world.name)
            self.assertEqual(args[args.index("--port") + 1], "25565")
            self.assertEqual(popen.call_args.kwargs["cwd"], world.parent.resolve())
            self.assertEqual(popen.call_args.kwargs["env"]["HERPS_PERF_BIND"], "100.80.12.34")
            popen.return_value.poll.return_value = None
            with self.assertRaisesRegex(ValueError, "already running"):
                launcher.launch_performance_server()
        self.assertEqual(properties.read_text(encoding="ascii"), "online-mode=false\n")

    def test_mod_import_is_disabled_until_reviewed_and_preserves_unknown_keys(self):
        self.launcher.game.mkdir(parents=True)
        settings = self.launcher.game / "horizon-mods.txt"
        settings.write_text("key.old.toggle:R\nmod.old:true\n")
        self.launcher.install_mod(runtime(self.root / "example.hmod"))
        mod = self.launcher.mods()[0]
        self.assertFalse(self.launcher.enabled(mod))
        self.launcher.set_enabled(mod, True)
        self.assertTrue(self.launcher.enabled(mod))
        self.assertEqual(pairs(settings)["key.old.toggle"], "R")
        self.assertEqual(pairs(settings)["mod.old"], "true")
        with self.assertRaises(ValueError):
            self.launcher.install_mod(runtime(self.root / "duplicate.hmod"))
        self.launcher.remove_mod(mod)
        self.assertFalse(mod.path.exists())
        self.assertEqual(len(list((self.launcher.state / "removed").glob("*.hmod"))), 1)

    def test_native_exact_revision_and_manifest_identity(self):
        self.assertTrue(inspect_mod(native(self.root / "valid.hnmod")).native)
        with self.assertRaises(ValueError):
            inspect_mod(native(self.root / "wrong.hnmod", "c" * 40))
        with self.assertRaises(ValueError):
            build_native(self.launcher, self.root, trusted=False)

    def test_native_build_discovers_user_rustup_without_shell_path(self):
        binary = "cargo.exe" if os.name == "nt" else "cargo"
        cargo = self.root / ".cargo/bin" / binary
        cargo.parent.mkdir(parents=True)
        cargo.write_bytes(b"owned tool fixture")
        cargo.chmod(0o755)
        self.assertEqual(find_cargo({"PATH": ""}, self.root), cargo.absolute())
        custom = self.root / "custom-cargo/bin" / binary
        custom.parent.mkdir(parents=True)
        custom.write_bytes(b"custom tool fixture")
        custom.chmod(0o755)
        self.assertEqual(find_cargo({"PATH": "", "CARGO_HOME": str(custom.parent.parent)}, self.root), custom.absolute())

    def test_mixin_source_copy_has_exact_revision_and_preserves_cache(self):
        source, work = self.root / "prepared", self.root / "work"
        source.mkdir()
        work.mkdir()
        stamp = source / ".herspers-prepared.json"
        stamp.write_bytes(b'{"original":"stamp"}')
        (source / "Cargo.lock").write_bytes(b"owned locked source")
        result = stage_native_source(source, work)
        self.assertEqual((result / ".horizon-revision").read_text(), REVISION)
        self.assertFalse((source / ".horizon-revision").exists())
        self.assertEqual((result / "Cargo.lock").read_bytes(), b"owned locked source")
        self.assertEqual(stamp.read_bytes(), b'{"original":"stamp"}')

    def test_native_bundle_stages_manifest_at_cli_mod_root(self):
        path = native(self.root / "staged.hnmod")
        files = archive(path)
        files["mixins/native_demo/engine/data/salt.txt"] = b"owned nested data"
        pack(path, files)
        before = path.read_bytes()
        destination = stage_native_mod(inspect_mod(path), self.root / "incoming")
        self.assertEqual(destination, self.root / "incoming/native_demo")
        self.assertTrue((destination / "horizon-mixin.toml").is_file())
        self.assertTrue((destination / "hook.rs").is_file())
        self.assertEqual((destination / "engine/data/salt.txt").read_bytes(), b"owned nested data")
        self.assertFalse((destination / "mixins").exists())
        self.assertFalse((destination / "horizon-native.json").exists())
        self.assertEqual(path.read_bytes(), before)

    def test_native_staging_refuses_wrong_namespace_before_writing(self):
        path = native(self.root / "valid-namespace.hnmod")
        mod = inspect_mod(path)
        files = archive(path)
        files["mixins/other/evil.rs"] = b"// outside the reviewed namespace"
        mod.path = pack(self.root / "changed.hnmod", files)
        incoming = self.root / "incoming"
        with self.assertRaisesRegex(ValueError, "namespace"):
            stage_native_mod(mod, incoming)
        self.assertFalse(incoming.exists())

    def test_archive_rejects_traversal_duplicates_and_expansion(self):
        for name in ("../evil", "/evil", "C:/evil", "a\\evil", "a/./evil", "a\0evil"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive(pack(self.root / "bad.zip", {name: "x"}))
        with self.assertRaises(ValueError):
            archive(pack(self.root / "big.zip", {"file": "abc"}), limit=2)
        with self.assertRaises(ValueError):
            archive(pack(self.root / "case.zip", {"File": "a", "file": "b"}))

    def test_invalid_runtime_and_api_are_refused(self):
        for manifest in ('id="../escape"\nname="X"\nversion="1"\napi="0.1"',
                         'id="x"\nname="X"\nversion="1"\napi="0.9"'):
            with self.assertRaises(ValueError):
                inspect_mod(pack(self.root / "bad.hmod", {"horizon-mod.toml": manifest, "mod.wasm": b"\0asm"}))

    def test_profiles_do_not_move_or_delete_saves(self):
        world = self.launcher.game / "saves/Existing/level.dat"
        world.parent.mkdir(parents=True)
        world.write_bytes(b"owned world fixture")
        original = self.launcher.game
        self.launcher.add_profile("modded")
        self.assertNotEqual(self.launcher.game, original)
        self.assertFalse((self.launcher.game / "saves").exists())
        self.assertEqual(world.read_bytes(), b"owned world fixture")
        for name in ("../escape", "default", "UPPER"):
            with self.assertRaises(ValueError):
                self.launcher.add_profile(name)

    def test_shader_selection_uses_actual_upstream_key_and_can_reset(self):
        shader = pack(self.root / "pack.zip", {"shaders/final.fsh": "// owned shader fixture"})
        self.launcher.install_shader(shader)
        graphics = self.launcher.game / "horizon-graphics.txt"
        update_pairs(graphics, {"unknownFutureOption": "42"})
        self.launcher.select_shader("pack.zip")
        self.assertEqual(pairs(graphics)["pickedShaderPack"], "pack.zip")
        self.assertEqual(pairs(graphics)["unknownFutureOption"], "42")
        self.launcher.select_shader("")
        self.assertEqual(pairs(graphics)["pickedShaderPack"], "")
        with self.assertRaises(ValueError):
            self.launcher.select_shader("../other.zip")

    def test_settings_preserve_multiplayer_resource_packs_and_create_backup(self):
        path = self.launcher.game / "options.txt"
        path.parent.mkdir(parents=True)
        original = 'lastServer:100.80.1.1:25565\nresourcePacks:["vanilla","file/test.zip"]\nrenderDistance:6\n'
        path.write_text(original)
        self.launcher.save_graphics(1920, 1080, 16, "auto")
        self.assertEqual(pairs(path)["lastServer"], "100.80.1.1:25565")
        self.assertEqual(pairs(path)["resourcePacks"], '["vanilla","file/test.zip"]')
        self.assertEqual(path.with_name(path.name + ".herps-backup").read_text(), original)

    def test_private_addresses_cannot_be_shell_options_or_public_hosts(self):
        self.assertEqual(server_address("100.80.12.34:25565"), "100.80.12.34:25565")
        for address in ("1.1.1.1:25565", "100.80.1.1:0", "--server", "100.80.1.1:70000"):
            with self.assertRaises(ValueError):
                server_address(address)

    def fixture_install(self):
        root = self.root / "Game $(literal)"
        bins = root / "bin"
        bins.mkdir(parents=True)
        json_write(root / "upstream.lock.json", {"commit": REVISION, "minecraft_version": "26.3", "minecraft_edition": "Java"})
        json_write(root / "build-metadata.json", {"stage_only": False, "architecture": "x86_64", "product_version": "0.2.3"})
        for name in ("horizon-client.exe", "horizon-prepare.exe"):
            p = bins / name
            p.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\nexit 0\n")
            p.chmod(0o755)
        launcher = root / "Herspers-Minecraft.exe"
        launcher.write_bytes(b"owned native entrypoint fixture")
        metadata = json.loads((root / "build-metadata.json").read_text())
        metadata["binaries"] = {p.name: {"sha256": digest(p)} for p in [*bins.iterdir(), launcher]}
        json_write(root / "build-metadata.json", metadata)
        self.launcher.config["installation"] = str(root)
        return Installation.inspect(root, enforce_platform=False)

    def test_windows_root_entrypoint_is_validated_at_its_real_package_path(self):
        install = self.fixture_install()
        self.assertEqual(Installation.inspect(install.root, enforce_platform=False).root, install.root)
        (install.root / "Herspers-Minecraft.exe").write_bytes(b"changed entrypoint")
        with self.assertRaisesRegex(ValueError, "Installation binary changed: Herspers-Minecraft.exe"):
            Installation.inspect(install.root, enforce_platform=False)

    def test_inspection_rejects_bedrock_staging_and_changed_binaries(self):
        install = self.fixture_install()
        metadata = install.assets / "build-metadata.json"
        data = json.loads(metadata.read_text())
        data["binaries"] = {"horizon-client.exe": {"sha256": "0" * 64}}
        json_write(metadata, data)
        with self.assertRaises(ValueError):
            Installation.inspect(install.root, enforce_platform=False)
        data["binaries"] = {}
        data["stage_only"] = True
        json_write(metadata, data)
        with self.assertRaises(ValueError):
            Installation.inspect(install.root, enforce_platform=False)

    @unittest.skipIf(os.name == "nt", "Owned POSIX child fixture; Windows CI covers native tests separately")
    def test_play_real_child_logs_exit_and_relaunch_without_touching_saves(self):
        installation = self.fixture_install()
        world = self.launcher.game / "saves/existing/level.dat"
        world.parent.mkdir(parents=True)
        world.write_bytes(b"preserve")
        with patch.object(self.launcher, "installation", return_value=installation):
            for _ in range(2):
                self.launcher.launch()
                with self.assertRaises(ValueError):
                    self.launcher.launch()
                self.launcher.child.wait(timeout=5)
                self.assertEqual(self.launcher.poll(), 0)
                self.assertIn("--resources", Path(self.launcher.session["log"]).read_text())
        self.assertEqual(world.read_bytes(), b"preserve")
        self.assertEqual(len(json.loads((self.launcher.state / "activity.json").read_text())), 2)
        self.assertFalse(self.launcher.operation_lock.exists())

    @unittest.skipIf(os.name == "nt", "Owned POSIX process fixture")
    def test_failed_resource_check_does_not_start_game_and_releases_lock(self):
        installation = self.fixture_install()
        installation.binary("horizon-prepare").write_text("#!/bin/sh\necho missing-fixture-resources\nexit 7\n")
        with patch.object(self.launcher, "installation", return_value=installation), self.assertRaisesRegex(ValueError, "resource validation"):
            self.launcher.launch()
        self.assertIsNone(self.launcher.child)
        self.assertFalse(self.launcher.operation_lock.exists())
        self.assertIn("missing-fixture-resources", (self.launcher.state / "resources-check.log").read_text())

    @unittest.skipIf(os.name == "nt", "Owned POSIX process fixture")
    def test_clean_launch_uses_separate_game_folder_and_original_binary(self):
        installation = self.fixture_install()
        with patch.object(self.launcher, "installation", return_value=installation):
            self.launcher.launch(clean=True)
            self.launcher.child.wait(timeout=5)
            self.launcher.poll()
            log = Path(self.launcher.session["log"]).read_text()
            self.assertIn(str(self.launcher.state / "clean-game"), log)

    def test_operation_lock_excludes_second_controller(self):
        other = Launcher(self.launcher.support)
        self.launcher.acquire()
        try:
            with self.assertRaises(ValueError):
                other.acquire()
        finally:
            self.launcher.release()
        other.acquire()
        other.release()


if __name__ == "__main__":
    unittest.main()
