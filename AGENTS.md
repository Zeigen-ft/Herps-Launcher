
## Performance server

Use `feature/herps-performance-server`, based on the GitHub default branch. Never push to or merge into main. Make one commit per phase named `perf-server phase N: ...`. Push only the feature branch and update its draft PR and benchmark table after each phase. If pushing is unavailable, report the local commit.
Keep the dedicated profile mod-free, Tailscale logic and ownership checks intact, and user worlds outside the checkout by default. Do not commit build output, worlds, logs, raw benchmarks, or credentials. Commit Cargo.lock and keep the Rust toolchain pinned. Record new crate justifications in docs/decisions.md. Use fmt, Clippy and tests in CI. Run benchmarks manually.
Use `scripts/perf-server/run.sh build` or `scripts/perf-server/run.ps1 build`, then the same entry point with `run`. Test with `python scripts/perf-server/test_profile.py` and run the connected smoke test with `python scripts/perf-server/smoke.py --accept-eula` after provisioning resources. See docs/perf-server/DEPLOY.md for host commands and benchmark steps, results.md for summaries and codex-setup.md for environment setup. Label local cloud measurements “sandbox, not representative”.

Run `python scripts/perf-server/benchmark.py --accept-eula` and repeat with `--after-first` on the owner's server. Use `python scripts/perf-server/micro.py` for the isolated selector comparison. Never run either benchmark in CI. The release-entrypoint test exercises the real EULA gate with an isolated unaccepted server.
