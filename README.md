# Herps Launcher 4.0.5

[**Download Windows Setup**](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-4.0.5-Windows-x64-Setup.exe) · [Windows portable ZIP](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-4.0.5-Windows-x64-Portable.zip) · [Release notes](https://github.com/Zeigen-ft/Herps-Launcher/releases/tag/v4.0.5)

[Mac Apple Silicon](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-Launcher-4.0.5-macOS-Apple-Silicon.dmg) · [Mac Intel](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-Launcher-4.0.5-macOS-Intel.dmg) · [SHA-256 checksums](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/SHA256SUMS.txt)

**[Set up all four mods together](docs/HERPS-4.md#four-mods)** from the game’s mods folder or Downloads. Herps can also look for missing files on Modrinth. Vantage HUD is included. [Try the Windows freeze workaround or record a session](docs/HERPS-4.md#live-diagnostics).

## Start here

- [Install or upgrade on Mac](docs/HERPS-4.md#mac-installation)

- [New users — install and play](docs/HERPS-4.md#first-installation)
- [Existing users — back up and upgrade](docs/HERPS-4.md#upgrade-from-an-older-version)
- [Set up the four mods](docs/HERPS-4.md#four-mods) · [Host or join a game](docs/HERPS-4.md#multiplayer) · [Troubleshooting](docs/HERPS-4.md#troubleshooting)

Herps 4.0 runs on Windows 10 and 11 x64 and macOS 15 or later and uses your own Minecraft Java Edition 26.3 files. First-time preparation requires JDK 25. The launcher includes the conversion tools. The four optional mod ports are partial.

[4.0 source](https://github.com/Zeigen-ft/Herps-Launcher/tree/v4.0.5/desktop) · [Mac source](https://github.com/Zeigen-ft/Herps-Launcher/tree/v4.0.5/mac401)

## Earlier launcher documentation

The sections below describe the original 0.1.0 code on this branch. See the [4.0 user guide](docs/HERPS-4.md) for the current release.

## What is included

- Seven pages: Home, Mods, Java Mods, Modpacks, Shaders, Multiplayer and Settings.
- Separate named profiles, existing-save preservation, game discovery and logs.
- Native `.hmod` content management and guarded, trusted `.hnmod` development tools.
- **Chainmail Plate and Boots 0.1.0**, optional and disabled by default; installation
  is restricted to an explicitly confirmed fresh disposable profile.
- The inspected FunCraft hotfix's bounded manual world-backup utility.
- A standalone, passive local RLCraft 2.9.3 archive inspector.

## Supported testing scope

| Target | Current evidence | Remaining acceptance |
| --- | --- | --- |
| Windows x64 | Destination native CI: 415 source tests passed, 14 platform/input skips; 68/68 installed cases. Earlier user-reported launch, both recipes, +1 Armor and inventory persistence; crafting/persistence in Survival and Creative | Rebuilt candidate and remaining physical installation, preservation, failure and gameplay edge cases |
| macOS Intel | Destination native DMG/architecture/helper checks; 426 source tests passed, 3 platform/input skips; 68/68 delivered cases | **All physical gameplay NOT RUN** |
| macOS Apple Silicon | Destination native DMG/architecture/helper checks; 426 source tests passed, 3 platform/input skips; 68/68 delivered cases | **All physical gameplay NOT RUN** |

Destination run [42144749724](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/42144749724)
passed all three targets and release-file assembly. Download the
[separate verified packages, guides and checksums](release/0.1.0/README.md);
read the [final migration report](docs/migration/RELEASE_PREPARATION_REPORT.md).
The older Windows report belongs to source run
[42118750443](https://github.com/Zeigen-ft/Herspers-Minecraft/actions/runs/42118750443).
Source run [42129264888](https://github.com/Zeigen-ft/Herspers-Minecraft/actions/runs/42129264888)
passed all three platforms and 68/68 frozen cases per platform. These results do
not physically accept rebuilt packages or certify every GPU/OS version.

**Earlier loading-logo stalls and initially empty recipe output remain unresolved.**
Later successful launches/crafting did not establish their causes or fixes.
See [the physical evidence](docs/targeted-porting/RLCRAFT_CHAINMAIL_VERIFICATION.md).

## Important limitations

**Full RLCraft and FunCraft compatibility is not supported. Original Forge/Fabric
JAR execution, Java bridges and whole-Modpack Play are not supported.** Java Mods
Build/Test stays disabled. Static analysis or data carry-over is not gameplay proof.
Chainmail is one independently authored native replacement; the FunCraft backup
is another small utility, not execution of either original pack.

Windows packages are unsigned. Mac packages use development/ad hoc signing and
are not notarized unless a package-specific verified receipt explicitly says
otherwise. Obtain Minecraft resources legitimately; game assets, original
modpack binaries, accounts and credentials are not included. Rust/Cargo is not
needed for normal installed use; JDK 25 is needed for resource preparation.

## Development and provenance

The full verified tree and history were imported from
`Zeigen-ft/Herspers-Minecraft`, `feature/herps-java-compatibility`, commit
`962a1ada14ec553c540347c539c2b9c112c0270d`. Both repositories' original histories
are retained. See [migration provenance](docs/migration/README.md),
[developer setup](docs/HERPS-LAUNCHER.md) and [the source lock](upstream.lock.json).
Legacy game-only/Bedrock tools remain for history and regression coverage; they
are not part of this launcher's release downloads. Heavy native builds run from
PR validation or explicit workflow dispatch; historical pipelines remain available
manually without automatically building unrelated products in this repository.

## Licenses and attribution

Launcher code and the new packaging/docs use **[GPLv3](LICENSE)**. The initial
empty destination repository's MIT notice is preserved separately in
[licenses/Herps-Launcher-initial-MIT.txt](licenses/Herps-Launcher-initial-MIT.txt);
it does not relicense imported GPL code. Horizon keeps its MIT license and
notices under [licenses](licenses). Chainmail recipe attribution, Qt/PySide and
other dependency notices are retained. Legacy Cinnabar/Bedrock terms remain
separate; no Bedrock binaries are in this release set.

This project is unofficial and is not endorsed by Mojang, Microsoft, Horizon's
maintainers or third-party mod authors.
