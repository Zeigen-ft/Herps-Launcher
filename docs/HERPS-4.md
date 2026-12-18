# Herps Launcher 4.0.5 for Windows and Mac

[Mac installation](#mac-installation) · [Windows installation](#first-installation) · [Upgrade from an older version](#upgrade-from-an-older-version) · [Four mods](#four-mods) · [Multiplayer](#multiplayer) · [Troubleshooting](#troubleshooting)

## Mac installation

[Mac Apple Silicon](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-Launcher-4.0.5-macOS-Apple-Silicon.dmg) · [Mac Intel](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-Launcher-4.0.5-macOS-Intel.dmg) · [Mac checksums](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/SHA256SUMS.txt)

1. Open **Apple menu → About This Mac**. For an M-series chip choose Apple Silicon. For an Intel processor choose Intel. Both builds target macOS 15 or later. They use ad hoc signatures and lack Apple notarization. Compare the DMG with the published checksum using `shasum -a 256`.
2. Stop any server, close the game and back up `~/Library/Application Support/Herspers Minecraft` and any external worlds. Open the DMG, drag **Herps Launcher.app** into Applications and eject the image. Herps 4.0.5 includes the game, mod tools and Metal support in one app.
3. Open Herps Launcher and select your profile. For first-time setup, run Minecraft Java Edition 26.3 once in the official launcher. Install JDK 25 and choose **Game setup**. The default folder is `~/Library/Application Support/minecraft`. If prompted, select the JDK bundle or its `Contents/Home` folder.
4. For the optional [four mods](#four-mods), use your original JARs on each computer. For [multiplayer](#multiplayer), connect Tailscale. On Mac, **Host performance server** uses the bundled engine and asks for the world and port. Keep Terminal open and type `stop` to save. Modded copies live under `~/Library/Application Support/Herspers Minecraft/servers`.

## Windows downloads

Choose **one** download for Windows 10 or 11 on a 64-bit Intel or AMD PC.

| Download | How to open it |
| --- | --- |
| [Windows installer](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-4.0.5-Windows-x64-Setup.exe) (recommended) | Run Setup. The desktop shortcut is optional. Open **Herps Launcher 4** from Start. |
| [Portable ZIP](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/Herps-4.0.5-Windows-x64-Portable.zip) | Right-click the ZIP, choose **Extract All**, then open **Herps 4 → Herps Launcher.exe**. Keep the folder together. |

The Windows files are unsigned. Download them from the [4.0 release page](https://github.com/Zeigen-ft/Herps-Launcher/releases/tag/v4.0.5). To verify a download, run `Get-FileHash` on it in PowerShell and compare the SHA-256 value with [SHA256SUMS.txt](https://github.com/Zeigen-ft/Herps-Launcher/releases/download/v4.0.5/SHA256SUMS.txt). The automatic source archives are for developers.

## First installation

Herps uses your own Minecraft Java Edition files. You can play without mods or Tailscale. Herps includes Python and the conversion tools, so you can skip the old build kits and Rust installation.

1. In the [official Minecraft Launcher](https://www.minecraft.net/download), install and run **Java Edition 26.3** once. Wait for the title screen and close the game.
2. Install a [Windows x64 JDK 25](https://adoptium.net/temurin/releases/?version=25&os=windows&arch=x64&package=jdk). Choose **JDK** so the installation includes the Java compiler.
3. Open Herps using one download above. If setup does not start automatically, choose **Home → Game setup**.
4. If asked, select the folder containing `versions`, `libraries` and `assets`. The usual location is `%APPDATA%\.minecraft`. If asked for Java, choose the JDK folder containing `bin\javac.exe`.
5. Choose **Download from Mojang** or **Choose server.jar** to use your own original 26.3 server JAR. Leave it unextracted. Herps verifies this file and uses it to prepare resources. This step does not start a server.
6. Wait for the ready message, then select **Home → Play**. Start a new single-player world to check the installation.

## Upgrade from an older version

Use these steps for Felled, 2.0, 3.0, 3.1 and earlier 4.0 releases, including Round 21 and 22 profiles.

1. Type `stop` in any running server console and wait for it to close. Exit the game and launcher.
2. Press **Win + R**, enter `%LOCALAPPDATA%\Herspers Minecraft`, and press Enter. Copy that folder to a separate backup location. Back up any server worlds kept elsewhere too.
3. Run 4.0.5 Setup to update Herps 4. Portable users should extract the ZIP into a new folder. Keep older engine, kit and model folders where they are. Existing profiles may still refer to them.
4. Open **Herps Launcher 4**. On **Home**, check the version and select your existing profile. If resources are already prepared, press **Play**. If preparation fails, follow steps 3–6 under [First installation](#first-installation).
5. Check that your worlds appear before opening an important save. If the launcher still points to an older portable game, select the bundled 4.0.5 game folder in Settings to use the updated engine.

For the earlier Felled graphics settings, choose **Settings → Felled preset → Save settings**. This selects 1280 × 720, 16 chunks and Vulkan. If you want to keep your existing graphics settings, skip this step.

## Four mods

Open **Home → Set up four mods** or use the same button under **Mods**. If you already have a working four-mod profile, select it and click **Use profile**. You can continue playing with the same worlds and mod lock.

![Herps four-mod setup with local folders and optional Modrinth lookup](four-mod-setup.png)

1. For a new profile, choose **Open game mods folder** and put the three original JARs there without extracting them. You can also leave them in Downloads or Downloads/HERPS MODS, or choose another folder. Setup checks the file contents, so a renamed copy works only if it matches the required build.

   | Mod | Original file |
   | --- | --- |
   | AdventureZ | `adventurez-fabric-1.6.2-26.3.jar` |
   | Stalwart Dungeons | `stalwart-dungeons-1.20.1-1.2.8.jar` |
   | L_Ender's Cataclysm | `L_Ender's Cataclysm 1.21.1-3.33.jar` |

2. If needed, check **Try Modrinth** to let the launcher contact Modrinth for missing files. It keeps verified downloads locally. Some versions may be unavailable. If setup lists a missing file, add that exact original JAR from the mod publisher and retry. Vantage HUD is included.
3. Review the permissions and choose **Install four mods**. Herps converts the JARs locally and selects a new profile such as `herps4`. The four enabled packages go in that profile’s `horizon-mods` folder. Keep converted files private. To join friends, choose **Multiplayer** with the matching profile active.
4. Press **Play** and create a **new** Creative world with commands enabled and Normal difficulty. Press **V** to toggle the HUD. Check the Creative inventory for the three content mods.
5. To test creatures, stand in an open area and run one command at a time. Move to a different spot between tests.

   ```mcfunction
   /place template adventurez:practice/deer ~5 ~ ~
   /place template stalwart_dungeons:practice/giddy_blaze ~5 ~ ~
   /place template stalwart_dungeons:practice/reinforced_blaze ~5 ~ ~
   ```

These are partial native conversions. Some creatures use substitutes, some Java abilities are missing, and some helmet details are simplified. Keep Litematica on a separate profile. To leave the mod setup, close the game and select your previous profile on Home.

## Multiplayer

Install [Tailscale](https://tailscale.com/download) on both PCs. Connect them to the same private network and allow access between them. On each PC choose **Multiplayer → Refresh Tailscale status**. Use the same version and matching profiles on each PC.

### Host with the four mods

1. Stop the original server and wait for it to save. Select your existing Round 22 or Herps 4 four-mod profile on Home. Keep its port lock, converted packages and model folders.
2. Choose **Multiplayer → Host performance server**. Follow the folder selection steps below if prompted. Check the destination in the confirmation window. The launcher copies the source world once into a separate folder on Windows under `%LOCALAPPDATA%\Herspers Minecraft\servers`. Later sessions with that profile and source path resume the copy.
3. The host verifies AdventureZ, Cataclysm and Stalwart Dungeons against the lock. Vantage runs on each client. Wait for **Done** and join using the matching profile. If the server asks you to review the EULA, use the path in the message.
4. Type `stop` to save. To use the original server again, switch to its original profile. Back up the modded copy separately.

### Villager transport

Use an empty rideable minecart on rails. Move it into contact with an awake villager. A powered activator rail ejects the passenger. For multiplayer, run the updated engine on the host and each client.

### Host a game

1. Use **Host regular server** for the standard host. To select a world, open **Multiplayer → Host performance server · Choose world…**. Stop the previous server before switching.
2. Choose a recent world, a server world or a save from the active profile. Use **Browse** for another folder containing `level.dat`. For a dedicated server, select the world folder named by `level-name` in its parent’s `server.properties`.
3. Check the port (usually `25565`) and save path. **Host in place** updates the selected server world. **Copy once and host separately** creates a dedicated copy. Choose the same original folder and profile later to **Resume server copy**. Progress on a separate copy stays there.
4. Review the Minecraft EULA if prompted. Select **Start server** and wait for **Done**. For a new private copy, enter `whitelist add PlayerName` in the console for each player, including yourself. Only allow trusted Tailscale peers. Offline names are unauthenticated.
5. Share the address and port privately. Keep the console open. Type `stop` and wait for shutdown before choosing another world.

### Join a game

1. On **Multiplayer**, enter the host's address and port in **Host address**, for example `100.80.12.34:25565`. Replace the example with the host's actual address.
2. Enter your own **In-Game Player Name** and choose **Save player name**. Keep using the same name to retain progress on private offline servers.
3. Select **Join**.

## Live Diagnostics

If the game freezes or graphics become corrupted on Windows, quit the game and note the existing renderer and render distance. Choose **Settings → DX12 · 12 chunks → Save settings** and relaunch. This optional workaround helped in one Windows test. To undo it, restore the previous settings and restart. On Mac, keep **Auto** for Metal.

To investigate a slowdown, open **Live Diagnostics**, check **Record diagnostics on the next Play or Join** and leave the launcher open while you play. Use **Copy report** or **Open reports folder** after the issue occurs. The report stays local, keeps the latest 300 samples and can affect performance while recording. Record the renderer separately because the report omits it. [Read the metrics guide](https://github.com/Zeigen-ft/Herps-Launcher/blob/v4.0.5/repair403/DIAGNOSTICS.md).

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Setup cannot find Minecraft | Run Java Edition 26.3 in the official launcher. Check for `versions\26.3\26.3.jar` inside the selected folder. |
| Java cannot be found | Install the x64 JDK 25, reopen Herps and select the folder above `bin`. |
| Server JAR download failed | Repeat **Game setup** and select **Choose server.jar** with the original 26.3 server JAR. |
| Game folder moved | Open **Settings → Felled preset → Save settings** or use **Find installation** to select the existing game folder. |
| Old worlds missing | Check the profile on Home. **Clean startup** uses a separate game directory. Return to the original profile and use normal **Play**. |
| Mods missing or wrong version | Check the three builds above. Choose the generated profile and use **Play**. Avoid importing the same mods twice. |
| Launch fails with mods | Try **Clean startup** to isolate the issue. Keep modded saves in their original profile. |
| Python icon on the Windows taskbar | Close Herps, run 4.0.5 Setup, then unpin the old Herps shortcut and pin **Herps Launcher 4** from Start. For portable installs, pin the extracted **Herps Launcher.exe**. |
| Low frame rate | Try the Felled preset, or reduce render distance under Settings. |
| Cannot join | Check the host console, Tailscale status, address, port and matching package versions. |

For help, open **Settings → Open launcher data**. Check `setup-4.log` for resource preparation, `four-pack.log` for conversion, or **Home → Live Game Log** for gameplay. Share only relevant error lines after removing private information.
