# Herps 26.3 optimized server candidate for Windows x64

## Run your existing server

1. In your current **server console**, type `horizon-report 30` and let it finish. This gives you a baseline for comparison. Type `stop` and wait for the server to close.
2. Press **Windows + R**, paste `%LOCALAPPDATA%\Herspers Minecraft\servers`, and press **Enter**. Copy the entire **tailscale** folder somewhere safe while the host is stopped. Keep your current host program for rollback.
3. Download the **Herps-Optimized-Server-Windows-x64** Actions artifact. In File Explorer right-click the ZIP, choose **Extract All**, and choose a **new program folder outside the server folder**.
4. Connect Tailscale. In the extracted folder double-click **Start-Existing-Server.cmd**. Check the printed **Private server folder** matches your existing host. Wait for **Done**. If asked for game resources, follow **INSTALL-WINDOWS.txt** and run **Setup.cmd** using your own matching Minecraft 26.3 resources and JDK 25.
5. Join with your usual client, server address, and exact same private player name. Check your character, inventory, existing builds, and installed world datapacks. Only the host needs this candidate.
6. Use this same **Start-Existing-Server.cmd** for future sessions. To switch back, type `stop`, wait for exit, and run your previous host program against the same folder. Keep your backup separate.

The shortcut checks for the existing `server.properties` at the Tailscale location above. If yours is elsewhere, open Command Prompt in the extracted program folder and use `Host-Tailscale.cmd --server-dir "D:\Your Existing Server"` with your actual folder. To test a backup copy separately, use this command with the full path to that copy. Run one host at a time. The existing Tailscale starter handles address, port, and private-host configuration as usual.

## Check performance and behavior

- On the same host, compare two 30-second runs with the same people, locations, view distance, active packs, and workload. Use `horizon-report 30` in the server console each time. The JSON and text output are under `reports` in the selected server folder. Compare **average**, **P95**, and **ticks over 50 ms**. A 20 TPS server has a 50 ms tick budget. Timings such as `tick_functions` appear inside `tick_mobs`; adding the two would count that work twice.
- With two players online, type `execute as @a run say present`. Expect one message per player. If you already use the native dynamic-lighting pack, test a held torch and walk across a chunk edge.
- In a disposable copy, collect XP from a familiar farm and pick up dropped stacks. Check that XP, ordinary drops, one-player sleep (if configured), and saved inventories still behave as expected. Run `stop`, restart and rejoin. If the comparison regresses, retain both reports and run the previous host. Review logs before sharing and remove private addresses, player names and paths.

## What this version implements

The supplied **Essentially Optimized (S) 26.3 1.0.0** archive (`820c755a679d8fb6bd4a4eb5e8e03704aede39533d30cbdc9c9a5b060e685996`, SHA-256) contains a Fabric Loader 0.20.1 index with 18 download references. It contains no mod binaries or server configuration overrides. This candidate implements selected performance goals in the native engine. The Java projects have not been bundled or executed.

| Referenced project(s) | Coverage in this candidate |
| --- | --- |
| Lithium, ServerCore | Faster command and datapack selection for player and marker targets. Skip unused type, rotation and filter lookups. Filters with potential side effects retain full candidate discovery. Mob AI, spawn caps, and distances keep their existing behavior. |
| Clumps | Faster nearby XP-orb discovery for large groups. Original merge timing, ID/value rules, pickup count, lifetime and collision bounds stay in effect. Clumps' alternative XP rules are outside this adaptation. |
| Get It Together, Drops! | Existing native nearby-item merging uses its original bounds and stack rules. No new drop behavior. |
| spark | Existing native console report now times datapack functions, scoreboard, advancements, leads, raids and spawners separately. No spark integration or web uploads. |
| Chunky | The engine already has its own pregeneration commands. Chunky schedules, command syntax and job files are outside this build. |
| VMP, Krypton, C2ME | No new network, chunk threading, or multiplayer protocol implementation. |
| ScalableLux, Alternate Current, zfastnoise | No lighting propagation, redstone or noise replacement. |
| FerriteCore, ModernFix | No new memory or startup subsystem. |
| Fabric API, Forge Config API Port, Cloth Config, zconfig | Fabric/Java infrastructure. This native candidate has no dependency on these libraries. |

This is a host-side engineering candidate. Multiplayer TPS and world behavior on a physical Windows host require an in-game comparison. The server folder, client, and mod folders do not need a new mod JAR or an .mrpack import.
