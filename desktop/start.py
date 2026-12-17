from pathlib import Path
import sys, os, traceback
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
try:
    from herps_launcher import app
    if sys.platform == "win32":
        from herps_launcher.core import Launcher, Installation
        class LocalLauncher(Launcher):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                configured=self.config.get("installation")
                if not configured or not Path(configured).is_dir():
                    for folder in (root.parent/"felled/Herspers-Minecraft",root.parent/"game/Herspers-Minecraft"):
                        try:
                            install=Installation.inspect(folder)
                            self.config.update(installation=str(install.root),installation_identity=install.build_identity())
                            break
                        except (ValueError, OSError, KeyError):
                            continue
                source=root.parent/"engine-source"
                if not self.config.get("native_source") and (source/".herspers-prepared.json").is_file():
                    self.config["native_source"]=str(source)
        app.Launcher=LocalLauncher
    raise SystemExit(app.main())
except Exception:
    if sys.platform != "win32":
        raise
    import ctypes
    error=traceback.format_exc()
    try:
        path=Path(os.environ["LOCALAPPDATA"])/"Herps-4-startup.log"
        path.write_text(error,encoding="utf8")
        error+=f"\nLog saved to {path}"
    except OSError:
        pass
    ctypes.windll.user32.MessageBoxW(None,error,"Herps Launcher 4.0 startup",16)
    sys.exit(1)
