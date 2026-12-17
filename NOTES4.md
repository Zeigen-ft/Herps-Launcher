## What's new

- Multiplayer clients now process more queued updates per frame while preserving order. Terrain loading adjusts to the work already waiting, so chunk loading competes less with block interactions.
- **Live Diagnostics** adds opt-in frame timing, graphics waits, packet backlog and interaction timing. Reports stay local and retain the latest 300 samples. [How to read the report](https://github.com/Zeigen-ft/Herps-Launcher/blob/v4.0.3/repair403/DIAGNOSTICS.md)
- The local mod converter recovers additional static block models from matching source archives. Existing packages stay locked. Some models still require custom rendering.
- Windows users can try **Settings → DX12 · 12 chunks → Save settings** and restart the game. The preset leaves your resolution alone. To undo it, restore your previous renderer and distance. Mac users can keep Auto for Metal.

### What we observed on Windows

One multiplayer test on a copy of an existing world recorded a 12.74-second freeze at 27 chunks. The client spent 12.73 seconds waiting for a frame surface. In a follow-up at 12 chunks, the player reported no freezes, corrupted graphics or delayed interactions. Across about five minutes of retained samples, the longest frame was 53 ms and median gameplay FPS was about 114.

The report confirms the distance but does not identify the renderer. This is a workaround from one machine. The underlying graphics stall remains under investigation. The follow-up still recorded packet queue pressure and three missing block model warnings. Mac validation covers packaging and startup, with no equivalent live gameplay measurement.

### Windows 10 or 11 x64

- [Setup](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.3/Herps-4.0.3-Windows-x64-Setup.exe) is recommended for new users and upgrades. Stop the server and close Herps before installing.
- [Full portable ZIP](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.3/Herps-4.0.3-Windows-x64-Portable.zip) — extract into a new folder and open Herps Launcher.exe.

### macOS 15 or later

[Apple Silicon](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.3/Herps-Launcher-4.0.3-macOS-Apple-Silicon.dmg) · [Intel](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.3/Herps-Launcher-4.0.3-macOS-Intel.dmg)

Quit Herps, open the matching DMG and copy Herps Launcher.app to Applications. Mac builds are ad hoc signed and lack Apple notarization. Windows builds are unsigned.

### Host and switch worlds

1. Back up saves. First-time users should follow the [game setup guide](https://github.com/Zeigen-ft/Herps-Launcher/blob/main/docs/HERPS-4.md) for Java Edition 26.3 and JDK 25. Use the same mod profile and package versions on each computer.
2. Connect to Tailscale. Only allow trusted peers because private names are unauthenticated. Select the profile on Home. Open Multiplayer and choose Host performance server.
3. Choose a server world or a save from your profile. Browse can select another folder containing level.dat. Check the destination before starting. Existing unmodded server worlds run in place. Single-player saves and four-mod server copies keep separate progress. Select the same original folder to resume its copy.
4. Review the Minecraft EULA if prompted. Wait for Done in the console. For a new private copy, type `whitelist add PlayerName` for each player including yourself. Join using the displayed address.
5. Type `stop` and wait for shutdown before choosing another world. Keep your original folders and profile lock.


Use the full installer, portable archive or disk image for this engine update. The separate Litematica client is unchanged. Keep a backup of your saves and profile locks. Game assets, private mod artwork and personal diagnostics are excluded.
