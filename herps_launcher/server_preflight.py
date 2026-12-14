"""Offline client and dedicated server package comparison for Porting Studio."""
from .port_lock import verify_side


def check_pair(lock, client_paths, server_paths):
    """Return verified per-side order and shared package IDs. Never starts a server."""
    client = verify_side(lock, client_paths, "client")
    server = verify_side(lock, server_paths, "server")
    shared = sorted(set(client).intersection(server))
    return dict(schema=1, client=client, server=server, shared=shared,
                status="files_match", gameplay="unverified")


def main():
    import argparse
    import json
    from pathlib import Path
    from zipfile import BadZipFile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lock", type=Path)
    parser.add_argument("client", type=Path, help="Directory of selected client .hmod files")
    parser.add_argument("server", type=Path, help="Directory of selected server .hmod files")
    args = parser.parse_args()

    def selected(folder):
        if not folder.is_dir():
            raise ValueError(f"Missing directory {folder}")
        files = [p for p in folder.iterdir() if p.suffix.lower() in (".hmod", ".hnmod", ".jar")]
        return sorted(files)

    try:
        lock = json.loads(args.lock.read_text(encoding="utf-8"))
        print(json.dumps(check_pair(lock, selected(args.client), selected(args.server)), indent=2))
    except (OSError, ValueError, BadZipFile, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
