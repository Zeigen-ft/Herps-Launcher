"""Read-only checks of saved settings. Never launch or export local paths."""
from . import core, preview_runtime, schematic_client


def report(app):
    lines = ["Saved desktop settings"]
    config = app.config

    def check(label, fn, absent=None):
        try:
            result = absent or fn()
        except FileNotFoundError:
            result = "missing files"
        except OSError:
            result = "cannot read files"
        except (ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            result = "check configuration or build"
        lines.append(f"{label} — {result}")

    # Reuse only this report's installation result. Launch still verifies afresh.
    verified = False

    def installed():
        nonlocal verified
        identity = app.installation().build_identity()
        if config.get("installation_identity") not in (identity, None):
            return "build differs from saved selection"
        verified = True
        return "verified " + identity[:12]

    def preview():
        selection = preview_runtime.resolve(app)
        if not selection:
            return "not selected"
        return "verified " + core.digest(selection[0])[:12]

    check("Platform", core.target)
    check("Installation", installed,
          None if config.get("installation") else "not selected")
    check("Rollback", lambda: app.rollback_candidate().build_identity()[:12],
          None if config.get("previous_installation") else "no previous selection")
    check("Preview", preview)

    def regular():
        app.check_regular_host_ports()
        return "installation and locks checked" if verified else "locks checked, verify installation"

    check("Regular host", regular)
    perf = config.get("performance_server")

    def performance():
        port = perf["port"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("invalid port")
        _, world = app._performance_server_paths(perf)
        app.check_host_ports(world.parent)
        return "server and world paths checked, locks checked"

    check("Performance host", performance, None if perf else "not configured")

    def schematic():
        if not config.get("schematic_profiles", {}).get(config["profile"]):
            return "off for this profile"
        if not app.schematic_payload:
            return "enabled but client missing"
        schematic_client.verified(app.schematic_payload)
        return "client verified" if app.schematic_enabled(app.mods()) else "native mods take priority"

    check("Litematica", schematic)
    lines.append("File checks only. No server or game started.")
    return "\n".join(lines)
