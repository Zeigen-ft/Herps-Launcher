Herps 3.1 Round 22 experimental pack for the R21 armor engine on Windows x64

If you have the private folder with packages and models, skip to INSTALL.
SETUP requires your existing working R21 kit including Cataclysm-Fixed and its
previously compiled conversion tools. Keep the armor engine, runtime.json
and herps-armor.json in D:\HERPS KIT. Put these two original JARs there too.
  adventurez-fabric-1.6.2-26.3.jar
  stalwart-dungeons-1.20.1-1.2.8.jar
Extract the setup ZIP and run Setup-22.cmd. No Java mod code runs.
The independent Vantage HUD module is prebuilt. No Vantage JAR is needed.
Default kit is %LOCALAPPDATA%\H21-vcb41bda\work. To override paths use
Setup-22.cmd "C:\path\to\work" "D:\folder containing armor engine"
Output is work\build\Herps22. Keep this private folder in place.

INSTALL
Home > + New. Create an empty profile called herps22. Leave Litematica off.
Mods > Install locked packages > packages\herps-ports.lock.json
Review all four modules and permissions, approve, then review the preview engine.
If needed select Mods > Select preview engine and choose
runtimes\x86_64-pc-windows-msvc\runtime.json and the sibling models folder
at the root of Herps22. Use Home > Play. Use only a new disposable world.
Switch back to your previous profile to undo. Keep the old engine and saves.

TEST in Creative with commands enabled, Normal difficulty, clear open ground.
Press V to toggle the HUD. Try /vlast after a death in the current session.
Run these one at a time in different locations.
/place template adventurez:practice/deer ~5 ~ ~
/place template stalwart_dungeons:practice/giddy_blaze ~5 ~ ~
/place template stalwart_dungeons:practice/reinforced_blaze ~5 ~ ~
/place template cataclysm:practice/coral_golem ~5 ~ ~

Partial native ports. AdventureZ by Globox_Z, Stalwart Dungeons by Furti_Two
and Zezer_123, Cataclysm by L_Ender. Vantage HUD is an independent adaptation
of selected features of Watrak's Vantage. Other encounters use substitutes.
Java mixins, many actions, original spawning and full gameplay parity are
incomplete. Live combined gameplay and dedicated servers are unverified.
The HUD is client only. Do not copy this profile to a production server.

The optional source folder contains the independent HUD implementation and
Horizon SDK (MIT, revision 7301f6fdd7f470b11317276e7a11b4dc615c137a).
For developers, run cargo-horizon-mod build in source with the matching tool
and Rust 1.95.0 with wasm32-unknown-unknown. No rebuild needed for setup.
