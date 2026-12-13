# Herps Litematica 0.5.0 for Dual Host

The Windows x64 edition includes a precompiled client for Herps Java 26.3
multiplayer RC1. Extract the complete package to a fresh directory. Open
Herps Launcher.exe there, select your existing profile and use the Litematica
option. Keep the existing Herps Felled installation and both servers intact.
Use a profile without other enabled native mods. The optional source .hnmod
is for developers who want to rebuild with matching engine sources.

Use the schematics folder of the active profile. Copy in a .litematic file
and use PLAY or JOIN. The mod works locally on both types of server.
Clean startup skips the helper. No Java mod or server installation is needed.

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
