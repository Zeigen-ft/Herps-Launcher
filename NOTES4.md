## Get started on macOS 15 or later

[Mac Apple Silicon](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/Herps-Launcher-4.0.1-macOS-Apple-Silicon.dmg) · [Mac Intel](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/Herps-Launcher-4.0.1-macOS-Intel.dmg) · [Mac checksums](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/SHA256SUMS-macOS.txt)

Choose the DMG for your Mac in **Apple menu → About This Mac**. Stop the server and quit the game before upgrading. Copy **Herps Launcher.app** to Applications and eject the DMG. The game and conversion tools are inside the app. These builds are ad hoc signed and lack Apple notarization.

Use **Game setup** with JDK 25 and your own Minecraft Java Edition 26.3 files. Mac uses Metal. **Host performance server** uses the bundled engine and asks for a world and port. To save and shut down, type `stop` in Terminal. [Mac setup and hosting guide](https://github.com/Zeigen-ft/Herps-Launcher/blob/main/docs/HERPS-4.md#mac-installation) · [Mac source](https://github.com/Zeigen-ft/Herps-Launcher/tree/release/herps-4.0.1-macos)

## Get started on Windows 10 or 11 (x64)

[Download Herps 4.0.1 Setup](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/Herps-4.0.1-Windows-x64-Setup.exe) · [Portable ZIP](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/Herps-4.0.1-Windows-x64-Portable.zip) · [Checksums](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.1/SHA256SUMS.txt)

1. Close older Herps windows. Run Setup and open **Herps Launcher 4** from Start. Portable users should extract the entire archive first. Choose only one download.
2. If you already have prepared resources, choose your existing profile and press **Play**. For a new PC, run your own Minecraft Java Edition 26.3 once in the official launcher. Use **Game setup** on Home to locate a JDK 25 and prepare game files. Choose the official server JAR locally or let setup download the verified file from Mojang.
3. For the optional mod profile, select **Set up four mods** and choose one folder containing the three original JARs below. Herps creates a separate profile, converts local data and selects the matching engine. Press **Play** and create a new world. Press **V** for the HUD.

## Modded hosting and villager minecarts

Stop the old server. On each computer, open 4.0.1 and select the matching four-mod profile. Existing Round 22 and 4.0.0 profiles with the original armor engine can use their current lock and model folders.

On the host, connect Tailscale and choose **Multiplayer → Host performance server**. On Windows, if prompted, select the bundled `performance-server` folder and the source world containing `level.dat`. Review the destination. The launcher copies the world once, then saves future progress to that profile’s separate copy. Keep the original profile’s port lock. AdventureZ, Cataclysm and Stalwart Dungeons run on both sides. Vantage runs on the client. Wait for **Done** before joining.

Bring an empty rideable minecart on rails into contact with an awake villager. A powered activator rail ejects the passenger. Use the updated engines on both the server and clients.

## What's included

- Dual Host with separate regular and performance server controls, the standard and Felled clients, and the optional Litematica client for separate profiles.
- Four-mod setup with embedded Python, Qt, native converters and the updated armor engine. No earlier Herps kit, Rust, Python installation or manual lock selection required.
- AdventureZ 1.6.2 for 26.3, Stalwart Dungeons 1.2.8 for 1.20.1 and L_Ender's Cataclysm 3.33 for 1.21.1 require your exact original JARs. The independent Vantage HUD adaptation is bundled.
- Includes the Cataclysm item compatibility fix, 13 wearable conversions, three Stalwart helmet texture repairs and 12 creature model pairs.

## Before you play

The unsigned Windows build shares existing launcher settings and profiles. Back up worlds and keep older game folders if existing profiles use them. The new mod profile is optional. These are partial native ports with some substitute encounters, missing Java mechanics and simplified helmet geometry. Full live gameplay and dedicated multiplayer parity are unverified. Tailscale is separate for private multiplayer. The packages exclude Minecraft game assets, the three original mods and personal saves. Keep converted files private.

Felled and the Litematica client are Windows options. Live Mac gameplay and multiplayer with the original mods remain unverified.
