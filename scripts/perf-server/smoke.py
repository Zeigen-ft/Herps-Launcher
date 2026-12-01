"""Start a disposable loopback host and verify its Minecraft status and mod registry."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
import uuid

import profile as host

MOD_CHECK = "Herps performance server: loaded mods=0"


def varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def read_int(stream):
    value = 0
    for shift in range(0, 35, 7):
        raw = stream.read(1)
        if not raw:
            raise EOFError("connection closed during status")
        value |= (raw[0] & 127) << shift
        if raw[0] < 128:
            return value
    raise ValueError("invalid status VarInt")


def status(port):
    import io
    name = b"localhost"
    hello = b"\0" + varint(0) + varint(len(name)) + name + struct.pack(">H", port) + b"\1"
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock, sock.makefile("rb") as stream:
        sock.sendall(varint(len(hello)) + hello + b"\1\0")
        length = read_int(stream)
        if not 1 <= length <= 1048576:
            raise ValueError("invalid Minecraft status size")
        raw = stream.read(length)
        if len(raw) != length:
            raise EOFError("incomplete Minecraft status")
        body = io.BytesIO(raw)
        if read_int(body) != 0 or read_int(body) != length - body.tell():
            raise ValueError("invalid Minecraft status response")
        return json.loads(body.read())


def wait_for(process, log, text, timeout):
    deadline = time.monotonic() + timeout
    with log.open("rb") as reader:
        tail = b""
        while time.monotonic() < deadline:
            tail = (tail + reader.read())[-131072:]
            if text.encode() in tail:
                return
            if process.poll() is not None:
                break
            time.sleep(0.15)
    raise RuntimeError(f"Missing {text!r}. Server output:\n{tail[-1600:].decode(errors='replace')}")


@contextmanager
def server(cfg, binary, directory, properties="", setup=None):
    # Only fresh scratch directories may be managed or shut down by this harness.
    directory.mkdir()
    if setup is not None:
        setup(directory)
    token = "herps-smoke-" + uuid.uuid4().hex
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    # The engine defaults to an empty active whitelist. Admit the local test clients.
    (directory / "server.properties").write_text(
        f"motd={token}\nserver-ip=127.0.0.1\nserver-port={port}\nwhite-list=false\n" + properties, encoding="ascii")
    (directory / "eula.txt").write_text("eula=true\n", encoding="ascii")
    cfg = cfg | {"data_dir": directory, "world": "world", "bind": "127.0.0.1", "port": port}
    cmd, env = host.launch(cfg, binary)
    log = directory / "console.log"
    with log.open("wb") as out:
        proc = subprocess.Popen(cmd, env=env, cwd=directory, stdin=subprocess.PIPE,
                                stdout=out, stderr=subprocess.STDOUT, text=True)
        try:
            wait_for(proc, log, "Done (", 300)
            wait_for(proc, log, MOD_CHECK, 5)
            response = status(port)
            if token not in json.dumps(response["description"]) or response["version"]["name"] != "26.3":
                raise RuntimeError("Unexpected status responder or game version")
            yield proc, port, log
        finally:
            if proc.poll() is None:
                try:
                    proc.stdin.write("stop\n")
                    proc.stdin.flush()
                    proc.wait(timeout=60)
                except (BrokenPipeError, subprocess.TimeoutExpired):
                    proc.kill()
                    proc.wait()
            proc.stdin.close()
        if proc.returncode:
            raise RuntimeError(f"Server exited with code {proc.returncode}")


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--resources")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--accept-eula", action="store_true", required=True,
                        help="accept the Minecraft EULA for disposable worlds")
    return parser


def main():
    args = arguments(__doc__).parse_args()
    cfg = host.read_config(args)
    if not cfg["resources"].is_dir():
        raise ValueError("Set the prepared resources directory first")
    binary = host.build(args.offline, bots=True)
    with tempfile.TemporaryDirectory(prefix="herps-perf-smoke-") as tmp:
        props = "online-mode=false\nview-distance=2\nsimulation-distance=2\ngamemode=creative\n"
        with server(cfg, binary, Path(tmp) / "host", props) as (_, port, _log):
            client = binary.with_name("horizon-bots" + binary.suffix)
            bot_report = Path(tmp) / "client.json"
            subprocess.run([str(client), "--server", f"127.0.0.1:{port}", "--bots", "1",
                            "--behaviour", "stand", "--view-distance", "2", "--seconds", "8",
                            "--report", str(bot_report)], stdout=subprocess.DEVNULL, timeout=150, check=True)
            report = json.loads(bot_report.read_bytes())
            if (report["joined"] != 1 or report["chunks"] < 1
                    or any(bot["error"] for bot in report["per_bot"])):
                raise RuntimeError("Smoke client did not complete login and receive terrain")
            print("PASS: Minecraft 26.3 status, one client joined and received chunks, loaded mods=0")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
