# Herps Litematica 0.3.0

Native client mod for Herps Launcher and Minecraft Java 26.3. The guide reads
schematics directly in single-player and multiplayer. No Fabric, MaLiLib,
Java Mods add-on or server installation is required to view outlines.

## Install once per profile

1. Close the game. Use the complete Herps 0.2.0 package. In Settings select
   the matching game and **Prepared native source** (`engine-source` from
   the same package). On Windows these are `game/Herspers-Minecraft` and
   `engine-source` next to Herps Launcher.exe.
2. Install Rust via rustup and run `rustup toolchain install 1.95.0 --profile minimal`.
   Windows also needs the Visual Studio C++ Build Tools with Desktop development
   with C++ and a Windows SDK. Mac needs Xcode Command Line Tools. Restart the
   launcher after installing the tools.
3. Select the profile on Home. In **Mods → Import mod…** select the intact
   `.hnmod` file. Select `herps_litematic`, choose **Enable / disable**, then
   **Rebuild native mods…** and wait for success. Native mods compile and run
   with your privileges. Review the source and trust only known packages.
   The first build needs network access and several GB of disk space.
4. Use **Settings → Open game data and saves**. Create a folder named
   `schematics` inside that directory. Copy a `.litematic` file there.
   Existing users can also reuse an already staged Herps region.
5. Launch with **PLAY** or **JOIN** on that profile. Clean startup and direct
   game shortcuts skip native mods. Press **M** in a world to show the guide
   at your feet. Press **M** again to turn it off. Use **Page Up** and
   **Page Down** for layers. No rebuild is needed when changing schematics.

## Commands

Both `/schem` and `/lite` are local commands. Type `/schem` to check installation.
The mod supersedes the built-in /lite handler while enabled.

- `/schem list` lists up to six files per page. Use `/schem list 2` for page two.
- `/schem load 1` loads file 1 at your feet. `/schem load 1 2` selects its second
  region. Files and regions are sorted by name and numbered from 1. With
  multiple files select one explicitly. Each region anchors independently.
- `/schem staged` reads a launcher-staged region with its saved coordinates.
  With no files in schematics, `/lite load` uses the staged region and **M**
  opens it on layer 1 at your feet.
- `/schem here` moves the minimum corner. `/schem layer 3`, `/schem up`,
  `/schem down`, `/schem status` and `/schem off` control the active guide.
  Reload after leaving the world, changing dimension or respawning.
- Cyan outlines indicate missing blocks, red indicates a mismatch and gold
  indicates an unknown block. Matching blocks disappear. Keep the HUD visible.
  Only the current layer within 16 blocks along X and Z is shown.

## Optional placement

Test with a backup world first. `/schem paste` previews nearby missing blocks
on the selected layer. Only `/schem paste confirm` requests changes. There
is no undo. Stay within 16 blocks of the layer. Placement needs Creative mode,
permission level 2 and a Horizon host that supports command batches. Server
permissions still apply. The server checks for air before setting each block.
This guide skips entities, block entity data, container contents and scheduled
ticks. Use `/schem status` to check the result after updates.

The reader accepts gzip Litematica versions 4–7 up to 32 MiB compressed and
expanded, with at most 1,048,576 cells and 262,144 positions per layer in the
selected region. To revert, disable this native mod and rebuild any remaining
native mods. With none enabled PLAY uses the original client.
