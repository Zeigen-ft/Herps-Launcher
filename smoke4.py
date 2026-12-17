"""Check extracted desktop payload on Windows, without starting a world."""
from pathlib import Path
import sys, os, tempfile, subprocess, runpy
base=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(base/'launcher'))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication
from herps_launcher import app,core,onboarding,schematic_client
import four_pack, nbtlib, yaml
from PySide6.QtCore import QTimer
assert app.__version__=='4.0.0'
with tempfile.TemporaryDirectory() as d:
    os.environ['LOCALAPPDATA']=d
    for folder in ['game/Herspers-Minecraft','felled/Herspers-Minecraft','performance-server']:
        core.Installation.inspect(base/folder)
    schematic_client.verified(schematic_client.bundled())
    binary=base/'launcher/engine/horizon-client.exe'
    assert core.digest(binary)==four_pack.ENGINE_SHA
    import json
    info=json.loads(subprocess.check_output([str(binary),'--launch-api'],timeout=45))
    assert info['minecraft']=='26.3'
    subprocess.run([str(base/'launcher/bin/cargo-horizon-mod.exe'),'check',str(base/'launcher/vantage_hud.hmod')],check=True,timeout=60)
    assert (base/'launcher/bin/horizon-port-pack.exe').is_file()
    assert core.digest(base/'launcher/vantage_hud.hmod')=='5b6bc29be039306a313e7a3aedb7c45bd715ec390c6772e807175295c5df7f85'
    def inspect():
        qt=QApplication([])
        launcher=app.Launcher()
        assert launcher.installation().root==(base/'felled/Herspers-Minecraft').resolve()
        assert not onboarding.check(launcher)[1]
        w=app.Window(launcher)
        w.show()
        assert '4.0.0' in w.windowTitle()
        for size in [(800,520),(1280,720)]:
            w.resize(*size)
            for page in range(7):
                w.navigate(page)
                qt.processEvents()
                assert w.pages.currentIndex()==page
        w.close()
        return 0
    app.main=inspect
    # Exercise the packaged launcher bootstrap without opening dialogs on CI.
    import ctypes
    ctypes.windll.user32.MessageBoxW=lambda *a: print(*a)
    runpy.run_path(str(base/'launcher/start.py'),run_name='__main__')
