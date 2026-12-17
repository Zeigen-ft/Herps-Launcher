# Herps 4.0.3 engineering candidate

This is an offline engine test kit for the 4.0.2 Dual Host launcher. Keep the existing distribution and profile locks. The application shell still identifies itself as 4.0.2. The engine emits build 403 on session start and V3 records the actual executable SHA-256. Old engines can still provide partial V2 data.

## Contents and verification

Extract to a short path. Check every entry against SHA256SUMS with sha256sum -c SHA256SUMS on Linux or shasum -a 256 -c SHA256SUMS on macOS. On Windows run the following from the extracted directory.

~~~powershell
Get-Content SHA256SUMS | ForEach-Object {
    $expected, $path = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash -ne $expected) { throw $path }
}
~~~

Use the included launcher source or apply cumulative.patch once in a clean checkout at the exact baseline in COMMITS.txt. The numbered patches in commits are an alternative using git am. The bundle restores exact commit identities with git fetch <bundle-path> refs/heads/local/agent3-403 followed by git switch --detach FETCH_HEAD in a disposable repository that contains the baseline. No push or release workflow is needed. The separately supplied preview source archive is already staged. Do not patch it again.

## Windows x64

Install Git, Python 3.12, Visual Studio 2022 C++ Build Tools with Windows SDK and rustup. From the source root in PowerShell, use a new staging location outside the repository. Staging fetches the hash-locked public upstream archive on cache miss. A fully extracted staged preview can instead be used directly at the Cargo step.

~~~powershell
rustup toolchain install 1.95.0 --profile minimal
$env:RUSTUP_TOOLCHAIN = "1.95.0"
$env:PYTHONUTF8 = "1"
$env:RUSTFLAGS = "-C link-arg=/STACK:16777216"
$env:CARGO_BUILD_JOBS = "3"
python tools/stage401.py preview C:/h403/preview
cargo build --locked --profile fast --manifest-path C:/h403/preview/Cargo.toml -p horizon-client --features mods --bin horizon-client
python repair403/stage_runtime.py C:/h403/preview/target/fast/horizon-client.exe C:/h403/verified
python repair403/native_smoke.py C:/h403/verified/horizon-client.exe
~~~

Repeat the stage and cargo steps with game for the regular client. For performance-server and felled use the corresponding variant inputs below. Only preview uses the modded runtime receipt.

## macOS

Use Xcode command line tools, Python 3.12, Git and rustup. Run natively on each architecture, Apple Silicon and Intel. Use an empty staging directory. From the source root run

~~~sh
rustup toolchain install 1.95.0 --profile minimal
export RUSTUP_TOOLCHAIN=1.95.0
stage=$(mktemp -d)
for variant in preview mac; do
  python3 tools/stage401.py "$variant" "$stage/$variant" || exit 1
  cargo build --locked --profile fast --manifest-path "$stage/$variant/Cargo.toml" -p horizon-client --features mods --bin horizon-client || exit 1
  lipo "$stage/$variant/target/fast/horizon-client" -verify_arch "$(uname -m)" || exit 1
done
python3 repair403/stage_runtime.py "$stage/preview/target/fast/horizon-client" "$stage/verified"
python3 repair403/native_smoke.py "$stage/verified/horizon-client"
~~~

Use the mac binary for the ordinary Mac game and dedicated path. mac401/package.py shows the packaging layout. Preserve application signing and validate both nested and outer signatures after local assembly. No signed Windows or macOS builds are included.

## Build inputs and test installation

For a Windows variant, extract its included variant archive into a fresh directory named variant at the source root, with variant/patches/upstream.json directly below it. Use only one variant at a time. The pinned launcher revisions for those patches are b30f89154e466cab5f21cd3531b87896ca0d5135 for performance-server and 21c14cbf524ebe7f855aa9d0513424237a111d5c for felled.

For a full local assembly follow assemble4.py or mac401/package.py using the existing reviewed dependencies, matching tools and newly compiled binaries. Windows uses inputs/<variant>/horizon-client.exe. Mac uses preview/horizon-client and mac/horizon-client. Let the assembly code regenerate build metadata, launcher/engine/runtime.json and herps_engine_payload.py. Preserve Litematica's separate verified binary. Do not run distribution workflows, overwrite an installation, substitute Linux executables, disable verification or hand-edit a package lock.

Test in a fresh OS account or VM with disposable launcher support folders, your legally prepared 26.3 game resources and JDK 25. Create a new plain profile and a new four-mod profile. Reimport the pinned private archives privately through the converter into new staging folders. Check the model audit and generated package hashes before selecting the matching verified runtime and models in Mods. Use the exact same newly built packages on all test peers. No production profile should select this candidate. Vantage stays client-side. Use fresh worlds for regular and performance hosting. Keep private Tailscale binding and normal EULA consent. Do not start two writers on a world.

To roll back, stop the server cleanly, exit the launcher and return to the untouched 4.0.2 installation and its original profile. In a disposable profile use the existing preview rollback only if the prior package lock still matches. Never downgrade a save in place. Keep the original port lock, resources and backup intact.

## Reproducible checks

From the source root with PySide6 installed, run python -m unittest -v test_host401 test_world_picker test_repair403. Use the named desktop modules because the repository also contains a legacy package with the same import name. Run python repair403/replay.py and sh repair403/probe.sh /path/to/staged-preview. The latter requires rustc. In a disposable staged engine run cargo test --locked --workspace --no-fail-fast --features horizon-client/mods and python -m unittest discover -s tests -v. For tool/test filename collisions run each test module separately using python -m unittest discover -s tests -p test_example.py -v. Run python repair403/extend_tests.py /path/to/fresh-preview from the launcher root to inject extra test-only Rust fixtures, then cargo test --locked -p horizon-client --features mods --lib --bin horizon-client in that staged copy. Keep test and production source directories separate.

The bundled Linux executable is a dev-profile, no-debug-symbol validation build using Rust 1.95.0, cargo build --locked -p horizon-client --features mods --bin horizon-client with CARGO_PROFILE_DEV_DEBUG=0. It requires compatible desktop Linux libraries including ALSA. Restore the executable bit after ZIP extraction if necessary. The desktop launcher's platform selector accepts Windows and macOS only. Verify the Linux receipt via python3 repair403/native_smoke.py /path/to/runtime/horizon-client.

The workspace mod sandbox tests require rustup target add wasm32-unknown-unknown for the selected toolchain. Run renderer tests with a Vulkan-capable adapter and line-level debug info, for example cargo test --locked --config 'profile.test.package.horizon-client-render.debug=1' -p horizon-client-render --lib. The API reference in repair403/generated is generated from the engine SDK by HORIZON_WRITE_DOCS=1 cargo test -p horizon-mods --features pack --test api_reference. Staging includes it so the comparison also works on source archives that omitted it.
