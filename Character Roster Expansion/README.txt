CHARACTER ROSTER EXPANSION 1.0 (Buzz Mod Manager mod)

Adds the Buzz! Quiz TV and Buzz! The Ultimate Music Quiz characters and costumes to Buzz! Quiz World,
with their voices and round animations (Pass the Bomb, Pie Fight, Over the Edge).

Install: put this folder in BuzzPrepare\addons\ (the Mod Manager must be installed), then in the
Mod Manager: Configure > choose your 3 game copies > Save & Build > switch ON.

Needs your own copies of:
  Buzz! The Ultimate Music Quiz  Europe  BCES00831
  Buzz! Quiz TV                  Europe  BCES00303
  Buzz! Quiz TV                  USA     BCUS98145
and Buzz! Quiz World BCES00647 prepared in BuzzPrepare (Recomp v0.3.27).

What's inside
  mod.json     what the mod needs and how the Mod Manager shows it
  recipe.bmm   how to rebuild each of the mod's 9170 files from those games. Every rebuilt file is
               checked against the version that was tested in game.

What the Mod Manager writes here
  config.json            your game paths
  files\                 the built files (about 400 MB), by game archive
  addon_manifest.json    what was built and from which copies
  original\              (while ON) the game's original files, put back when you switch OFF
  applied.json           (while ON) what was changed in the game
  build.log, on-off.log

While ON, the mod changes in game\runtime:
  disc\PS3_GAME\USRDIR\GAME\GLOBAL.PAK, GLOBALSCRIPTS.PAK
  dev_hdd0\game\BCES00647\USRDIR\Patched\GLOBALSCRIPTS.SDAT.dec
  and adds disc\PS3_GAME\USRDIR\GAME\CHRSND02/03/05/08/12/13/18/25/35/46.PAK
