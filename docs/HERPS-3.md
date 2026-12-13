# Herps Launcher 3.0.0 for Windows x64

Install the Setup build alongside Felled or extract the portable ZIP to a short folder such as C:\Herps3. Open Herps Launcher.exe. Keep the entire application folder together. Do not run horizon-client.exe directly.

The launcher shares your existing launcher settings and profile data. Back up your game data and stopped server world before changing versions. Never start two servers on the same world.

* To use your existing Felled game, choose Settings → Felled preset, check the path and save settings. The preset looks for Herps Felled in your local Programs folder first, then uses the bundled Fix3 game. This selects 1280 × 720, render distance 16 and Vulkan. It leaves the prepared source field alone. Auto-detect source can find a matching source for native builds.
* Home → Play uses your configured client unless you enable a client modification. Turn Litematica off and disable native mods to run the original game. Clean startup uses a separate empty game folder.
* To use the prebuilt guide, enable Litematica on Home, import a .litematic file and use Play or Join. Press M in game. No Rust build is required for this client. Other native mods require their own build. The separate 0.2.0 viewer in litematica is for the Java Mods page.
* Multiplayer → Host regular server uses the selected installation. Host performance server uses your saved server program and world. For a new setup select Herps Launcher\performance-server and then the exact world folder containing level.dat, one level below server.properties. Confirm the path and port before hosting. Connect Tailscale first. Type stop in the hosting console before closing it.
* Clone copies graphics settings only. Remove hides a profile and preserves its files. Select a previously removed profile by creating a profile with its original ID.
