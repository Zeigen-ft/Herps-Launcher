# Herps Litematica 0.4.0

Native client mod for Herps Launcher and Minecraft Java 26.3. The guide reads
schematics directly in single-player and multiplayer. No Fabric, MaLiLib,
Java Mods add-on or server installation is required to view the preview.

## Update from 0.3.0

Close the game, select your current profile and open **Mods**. Select
`herps_litematic 0.3.0` and choose **Remove to backup**. Import 0.4.0, enable
it and **Rebuild native mods…** once. Keep the same source folder and
schematics. The old and new packages share an ID.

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
   game shortcuts skip native mods.

## Controls

Press **M** to open or close the keyboard menu. Use arrows and Enter to
choose **Load schematic**, then select a file. Backspace returns. This HUD
does not pause gameplay. Use **End** to hide or show the preview, **Home**
to show all layers, and **Page Up/Down** to isolate and change layers while
the menu is closed. While aiming at a block, press **comma** to select a
matching item already in your hotbar. Keep the HUD visible.

Both `/schem` and `/lite` run locally. Use `/schem menu` to open the menu.
The following examples use the short command names after `/schem`.

- `list`, `list 2`, `load 1` and `load 1 2` list files, change pages, load a
  whole file or load just its second region. Numbers start at 1. Loading a
  file replaces the active placement. Combined regions retain their relative
  offsets and anchor at the minimum corner. `staged` uses a launcher plan.
- `here`, `move 2 0 -3`, `rotate`, `mirror x` and `mirror z` reposition the
  guide. Each rotation turns 90 degrees clockwise around the bounding box,
  keeping its minimum corner fixed. Block directions use the game tables.
- `all`, `layer 3`, `up`, `down`, `opacity 55`, `wire`, `hide`, `show`,
  `status` and `off` adjust or unload the guide. Missing blocks use ghost
  models, mismatches use red outlines and unsupported states use gold.
  Wireframe mode shows missing blocks in cyan. The crosshair shows states.
- `materials` counts known missing plus incorrect blocks, total target blocks
  and unverified blocks per type. These are block counts, so multi-block
  items can differ. `verify` shows totals and the first 512 discrepancies
  including extra blocks. Reopen either list to refresh it.
- `remember base` saves a copy of the transformed placement under the active
  profile. `restore base` opens it at the saved coordinates in the same
  dimension. Names are shared across worlds in that profile. Use a new
  name each time. Active previews clear when you change worlds or dimensions.
- Stand at opposite corners and run `pos1` and `pos2` at your feet. Use
  `save house` to write a new `schematics/house.litematic` from loaded
  blocks. Use letters, digits, underscores or hyphens. Existing files are
  preserved. Only capture builds you have permission to copy.

## Preview limits

The preview covers loaded chunks within 64 blocks on each axis. High-density
views are capped at 32,768 models, 400,000 vertices and 8,192 outline boxes.
Fluids, animated models, and special blocks can differ or lack geometry.
Switch to wireframe to check those positions. The keyboard menu supports
one active placement. The mod does not run Fabric code, automate survival
placement or reproduce the full Fabric interface.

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
