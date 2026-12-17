"""Build the desktop engine variants from their original patch sets."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

from prepare_upstream import ROOT, prepare
from stage_model_preview import replace_once, integrate_latency


def stage(variant, destination):
    if variant == "preview":
        subprocess.run([sys.executable, "tools/stage_model_preview.py", "--native-content",
                        str(destination)], check=True)
    else:
        manifest = ROOT / ("variant" if variant not in ("game", "mac") else ".") / "patches/upstream.json"
        source = prepare(json.loads((ROOT / "upstream.lock.json").read_text()), manifest,
                         ROOT / ".cache/herspers-upstream")
        shutil.copytree(source, destination)
    if variant == "preview":
        # The baseline probe predates the modded PlayerView health field.
        shutil.copyfile(ROOT / "repair403/generated/mods-reference.md",
                        destination / "docs/api/mods-reference.md")
        probe = destination / "crates/horizon-client/examples/probe/mob_ai_probe.rs"
        replace_once(probe, "            PlayerView {", "            PlayerView {\n                herps_max_health: 20.,")
    if variant in ("preview", "mac"):
        # Enforce the private address even when server.properties has a stale IP.
        source = destination / "crates/horizon-client/src/game/dedicated.rs"
        replace_once(source, "    props.store(&settings)?;", """    props.store(&settings)?;
    let mut props = props;
    if let Some(value) = std::env::var_os("HERPS_PERF_BIND") {
        let ip: std::net::Ipv4Addr = value.to_str().ok_or("Invalid Tailscale address")?.parse()?;
        if u32::from(ip) >> 22 != u32::from(std::net::Ipv4Addr::new(100, 64, 0, 0)) >> 22 {
            return Err("Expected a private Tailscale address".into());
        }
        props.server_ip = ip.to_string();
        props.online_mode = false;
    }""")
    subprocess.run(["git", "apply", "--whitespace=nowarn",
                    str(ROOT / "patches/villager-minecart.patch")], cwd=destination, check=True)
    if variant != "preview":
        src = destination / "crates/horizon-client/src"
        integrate_latency(src)
        marker = '#[cfg(all(test, feature = "mods"))]\nmod tests {'
        replace_once(src / "game/mods.rs", marker, marker.replace("mod tests", "mod layout_tests"))
    subprocess.run(["git", "apply", "--whitespace=nowarn",
                    str(ROOT / "patches" / (f"engine403-{variant}.patch"
                        if variant in ("felled", "performance-server") else "engine403.patch"))],
                   cwd=destination, check=True)


if __name__ == "__main__":
    stage(sys.argv[1], Path(sys.argv[2]).resolve())
