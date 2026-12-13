# Dual Host with Herps Litematica 0.5.0

This portable Windows x64 build includes a precompiled schematic guide for the Java 26.3 multiplayer RC1 client. It uses your existing profile and resource files. It does not install a server mod or overwrite Herps Felled. Your original launcher remains available.

1. Close the game and launcher. Extract the whole ZIP to a new short folder such as `C:\HerpsLite`. Open **Herps Launcher → Herps Launcher.exe** there. Look for **Litematica 0.5.0** in its title.
2. On **Home**, select your usual profile. Leave **Litematica** checked. Keep your usual installation, graphics settings, server settings and private player name. No native rebuild is needed.
3. Click **Import .litematic…** and choose your file. **Open schematics** shows the active profile's files. Existing files are kept. The game validates the schematic when you load it.
4. Use **PLAY** for single-player or **Multiplayer → JOIN** for a server. In a world, press **M**, choose **Load schematic** with the arrow keys and Enter, then choose a file. Alternatively enter `/schem list` followed by `/schem load 1` for the first file.
5. **Home** on your keyboard shows all layers. **Page Up** and **Page Down** isolate layers. **End** hides or shows the preview. Use `/schem here` to move it to your feet or `/schem off` to unload.

## Switching back

Close the game and uncheck **Litematica** on Home. The next PLAY or JOIN uses the original client for that profile. **Clean startup** always uses the original client with isolated game data. The regular and performance hosting buttons always use their existing server programs.

An existing enabled native mod set takes priority. If the checkbox is unavailable, use a profile without other enabled native mods. Do not remove content mods required by saves. You do not need to import the bundled developer .hnmod, a Fabric JAR or MaLiLib.

## Limits

The textured guide, verifier, material list and navigation work on the client. It is an independent native implementation with one active placement. Some special blocks or liquids can look different. For outlines use `/schem wire`. Optional Creative placement needs permission and a compatible host. Previewing alone does not paste blocks. Back up worlds before confirming placement. See LITEMATICA.txt for full controls.
