# BuzzQWMods

Mods, fixes and ideas for [Buzz! Quiz World Recomp](https://github.com/mario910/buzz-quizworld-recomp), by eftsev.

## New mods

For **v0.3.31 and later**. These are `.buzzmod` files for the game's own **Mods** menu:

- [**Longer Final Countdown**](<Longer Final Countdown/README.md>): 150 bars instead of 100, taller podiums, a pause between questions, and the same speed for 2–4 and 5–8 players.

To install:

1. Open **Mods** in BuzzSetup, or **… → Mods** in Question Studio.
2. Enter `eftsev/BuzzQWMods` and select **Check GitHub release**.
3. Choose a mod, install it and restart the game.

You can also download the files from the [latest release](https://github.com/eftsev/BuzzQWMods/releases/latest).

### Preview for the next game version

- [**Character Roster Expansion**](<Character Roster Expansion/README.md>): up to 14 more characters from your own Quiz TV and Ultimate Music Quiz discs. It needs Mod API 5 and **does not work with v0.3.31**.

## Studio patches

Changes to Question Studio cannot be `.buzzmod` files. They are in [**Patches**](Patches), for **v0.3.31** on Windows:

- [**Studio Patches Manager**](<Patches/Studio Patches Manager>): adds **… → Studio patches…** to Question Studio, where each patch is switched on or off. Copy the folder's contents into your BuzzPrepare folder, close Question Studio and run `Install-StudioPatches.bat`. `Uninstall-StudioPatches.bat` puts the original Studio back.
- [**Enhance All Clips**](<Patches/Enhance All Clips/README.txt>): makes generated question clips sound crisp in-game and evens out their loudness with the game's own. Copy the folder into `BuzzPrepare\patches\`.

## Legacy mods

[**Legacy Mods (version 0.3.29)**](<Legacy Mods (version 0.3.29)/README.md>) holds all the earlier mods and the Buzz Mod Manager. They are final, work up to **v0.3.29**, and are no longer supported. Do not install them on newer versions.

Many of them have since been adapted into the Recomp and Question Studio.

## License

[MIT](LICENSE)
