"""Check extracted desktop payload on Windows, without starting a world."""
from pathlib import Path
import json, sys, os, tempfile, subprocess, runpy
base=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(base/'launcher'))
os.environ['QT_QPA_PLATFORM']='windows'
from PySide6.QtWidgets import QApplication
from herps_launcher import app,core,onboarding,schematic_client
import four_pack, nbtlib, yaml
assert app.__version__=='4.0.5'
with tempfile.TemporaryDirectory() as d:
    os.environ['LOCALAPPDATA']=d
    for folder in ['game/Herspers-Minecraft','felled/Herspers-Minecraft','performance-server']:
        installation = core.Installation.inspect(base/folder)
        info = subprocess.check_output([str(installation.binary("horizon-client")), "--launch-api"], timeout=45)
        assert json.loads(info)["minecraft"] == "26.3"
    schematic_client.verified(schematic_client.bundled())
    binary=base/'launcher/engine/horizon-client.exe'
    assert core.digest(binary)==four_pack.ENGINE_SHA
    info=json.loads(subprocess.check_output([str(binary),'--launch-api'],timeout=45))
    assert info['minecraft']=='26.3'
    assert core.perf_server.supports_private_bind(binary)
    data = Path(d) / "server"
    data.mkdir()
    cmd, env = core.perf_server.launch(dict(data_dir=data, resources=Path(d), world="Survival",
                                             bind="100.80.1.2", port=25565), binary)
    subprocess.run(cmd + ["--initSettings"], stdin=subprocess.DEVNULL, env=env, cwd=data, check=True, timeout=45)
    assert (data / "server.properties").is_file()
    assert "eula=false" in (data / "eula.txt").read_text()
    env["HERPS_PERF_BIND"] = "0.0.0.0"
    assert subprocess.run(cmd + ["--initSettings"], stdin=subprocess.DEVNULL, env=env, cwd=data, timeout=45).returncode != 0
    subprocess.run([str(base/'launcher/bin/cargo-horizon-mod.exe'),'check',str(base/'launcher/vantage_hud.hmod')],check=True,timeout=60)
    assert (base/'launcher/bin/horizon-port-pack.exe').is_file()
    assert core.digest(base/'launcher/vantage_hud.hmod')=='5b6bc29be039306a313e7a3aedb7c45bd715ec390c6772e807175295c5df7f85'
    def inspect():
        qt=app.create_application([])
        identity = ctypes.c_wchar_p()
        ctypes.OleDLL("shell32").GetCurrentProcessExplicitAppUserModelID(ctypes.byref(identity))
        try:
            assert identity.value == "Herspers.HerpsLauncher.4", identity.value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(identity)
        assert not qt.windowIcon().pixmap(32, 32).isNull()
        launcher=app.Launcher()
        assert launcher.installation().root==(base/'felled/Herspers-Minecraft').resolve()
        assert not onboarding.check(launcher)[1]
        w=app.Window(launcher)
        w.show()
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QPushButton
        from herps_launcher.quick_pack import SOURCES
        assert set(four_pack.EXPECTED) == set(SOURCES)
        seen = []
        def review_dialog():
            dialog = qt.activeModalWidget()
            if isinstance(dialog, QDialog):
                seen.extend(b.text() for b in dialog.findChildren(QPushButton))
                dialog.reject()
        QTimer.singleShot(100, review_dialog)
        w.four_mod_setup()
        assert "Install four mods" in seen and "Open game mods folder" in seen
        assert launcher.config["profiles"] == ["default"]
        qt.processEvents()
        from ctypes import wintypes
        send = ctypes.windll.user32.SendMessageW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        send.restype = wintypes.HICON
        for size in (0, 1):
            assert send(int(w.winId()), 0x007F, size, 0), "WM_GETICON failed"
        print("Herps shell identity and small and large window icons verified")
        assert '4.0.5' in w.windowTitle()
        for size in [(800,520),(1280,720)]:
            w.resize(*size)
            for page in range(8):
                w.navigate(page)
                qt.processEvents()
                assert w.pages.currentIndex()==page
        w.dx12_preset()
        assert w.distance.value() == 12 and w.backend.currentText() == "dx12"
        w.close()
        return 0
    app.main=inspect
    # Exercise the packaged launcher bootstrap without opening dialogs on CI.
    import ctypes
    ctypes.windll.user32.MessageBoxW=lambda *a: print(*a)
    runpy.run_path(str(base/'launcher/start.py'),run_name='__main__')
