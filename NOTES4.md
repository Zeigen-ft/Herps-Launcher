## World Picker

Choose **Multiplayer → Host performance server · Choose world…** to switch saves. The picker shows the source folder, where progress will be saved and the port. Recent selections are saved per profile.

### Windows 10 or 11 x64

- [Setup](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/Herps-4.0.2-Windows-x64-Setup.exe) is recommended for new users and upgrades. Stop the server and close Herps before installing.
- [Small update for stock 4.0.1](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/Herps-4.0.2-Windows-x64-Update.zip) — extract all files to a separate folder and run **Install.cmd**. This targets the default installation. For a portable install, extract the update beside Herps Launcher.exe. Use **Restore.cmd** to undo the small update. If you installed the earlier World Picker patch, use Setup instead.
- [Full portable ZIP](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/Herps-4.0.2-Windows-x64-Portable.zip) — extract into a new folder and open Herps Launcher.exe.

### macOS 15 or later

[Apple Silicon](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/Herps-Launcher-4.0.2-macOS-Apple-Silicon.dmg) · [Intel](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/Herps-Launcher-4.0.2-macOS-Intel.dmg)

Quit Herps, open the matching DMG and copy Herps Launcher.app to Applications. Mac builds are ad hoc signed and lack Apple notarization. Windows builds are unsigned.

### Host and switch worlds

1. Back up saves. First-time users should follow the [game setup guide](https://github.com/Zeigen-ft/Herps-Launcher/blob/main/docs/HERPS-4.md) for Java Edition 26.3 and JDK 25. Use the same mod profile and package versions on each computer.
2. Connect to Tailscale. Only allow trusted peers because private names are unauthenticated. Select the profile on Home. Open Multiplayer and choose Host performance server.
3. Choose a server world or a save from your profile. Browse can select another folder containing level.dat. Check the destination before starting. Existing unmodded server worlds run in place. Single-player saves and four-mod server copies keep separate progress. Select the same original folder to resume its copy.
4. Review the Minecraft EULA if prompted. Wait for Done in the console. For a new private copy, type `whitelist add PlayerName` for each player including yourself. Join using the displayed address.
5. Type `stop` and wait for shutdown before choosing another world. Keep your original folders and profile lock.

This launcher update retains the 4.0.1 engines. Mod ports remain partial. The installer, upgrade, world selection and startup checks do not cover a live multiplayer session. Private mod artwork, game assets and personal saves are excluded.

[SHA-256 checksums](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.2/SHA256SUMS.txt) · [Previous release](https://github.com/Zeigen-ft/Herps-Launcher/releases/tag/v4.0.1)
