# Herps Launcher 0.2.0 prerelease

This full launcher and Minecraft 26.3 client update includes the private multiplayer
RC fixes, a verified optional add-on installer and in-game schematic support.
The Windows installer keeps the same application identity as 0.1.0.

## Update an existing installation

1. Close the launcher, client and server. Back up the complete Herspers Minecraft
   support folder and any separately hosted worlds. Keep the previous installer.
2. Verify the downloaded files against SHA256SUMS.txt. Run Windows x64 Setup,
   extract the portable ZIP into a new folder, or replace both Mac applications
   together. Keep all profiles, resources and required mods in place.
3. Open Settings → Validate installation. Check the game path and your existing
   multiplayer name. Test a disposable profile before opening a backed-up save.

## Optional download

Install `Herps-Litematica-0.2.0.herpsaddon` once through **Java Mods → Install
Litematica…**. Open a local .litematic file and stage one region. Select PLAY
and use `/lite load`, `/lite here`, `/lite layer 1` and `/lite status`.
The add-on is independent of the Fabric JAR. No schematic is included.

Placement needs Creative mode and command permission level 2. For multiplayer,
use an updated Horizon host with command batches enabled. Preview with
`/lite paste` and apply with `/lite paste confirm`. Placement only fills air
near the player on the active layer. Entities and block entity data are excluded.
There is no undo. Test on a copy of your world.

Windows packages are unsigned. Mac apps use development signing and are
unnotarized. Live gameplay and physical upgrades remain unverified.
See INSTALLATION.md for resource setup and recovery instructions.
