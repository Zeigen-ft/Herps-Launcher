# Cloud and offline setup

Use Python 3.11+, Git, rustup and the platform C/C++ linker. In the repository run `rustup show active-toolchain` and `python tools/prepare_upstream.py` while network is available. It downloads the archive at the exact commit and verifies SHA-256. In the printed engine directory run `cargo fetch --locked`. Return to this checkout. Use the normal run script with `build --offline` and `run --offline` after setup. Preserve the source archive under .cache/upstream, Cargo's registry cache and the pinned toolchain. Copy your legally prepared 26.3 resources to the server separately. Do not put assets in Git.

For a small workspace, configuration and unit tests run without game assets. Linking the native engine requires substantially more storage. A hosted CI compilation does not verify a physical host. Use the smoke test with resources and run benchmarks on the target host.
