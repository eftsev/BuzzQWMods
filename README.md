# BuzzQWMods

Mods, fixes and ideas for [Buzz! Quiz World Recomp](https://github.com/mario910/buzz-quizworld-recomp), by eftsev.

## Game mods

- [**Categories on Final Countdown**](<Categories on Final Countdown/README.md>): before Final Countdown every player picks 1 of 4 categories, and the round plays only those, taking turns. For 2–8 players, on **v0.3.32-1**.
- [**Character Roster Expansion**](<Character Roster Expansion/README.md>): 14 more characters and 69 skins. You get the missing characters of Quiz TV and The Ultimate Music Quiz, extra skins for Quiz World's own characters (Quizman, El Hefe, Overlord and more), and region-exclusive skins from the USA versions. Built on your PC from your own games. Contains no game data. For **v0.3.32-1** (and v0.3.31) on Windows; needs Studio Patches Manager (below) for its **Configure…** button.
- [**Even Higher Stakes**](<Even Higher Stakes/README.md>) (was Riskier Betting): High Stakes bets are 200, 400, 600 and 800 instead of 50, 100, 250 and 500, and the player in last place may get a rare Jackpot offer to bet everything. For **v0.3.31 or later**.
- [**Extended Rounds (5–8 players)**](<Extended Rounds/README.md>): Pass the Bomb, Pie Fight, Point Stealer and Eliminator with 5–8 players, now with Buzz throwing the pie. Built on mario910's port of the original 8-Player Rounds, and replaces it: switch the other Extended rounds mod off. For **v0.3.32-1** and **v0.3.33**.
- [**Longer Final Countdown**](<Longer Final Countdown/README.md>): 150 bars instead of 100, taller podiums, up to 60 questions with a pause between them, and the same speed for 2–4 and 5–8 players. For **v0.3.31 or later**.
- [**Over the Edge Commentary**](<Over the Edge Commentary/README.md>): Buzz also comments in Over the Edge with 5–8 players. For **v0.3.32-1**.
- [**Point Stealer Reimagined**](<Point Stealer Reimagined/README.md>): everybody answers in secret, and the fastest right answer steals 600 points, only from players who were wrong. Ties share a bonus. For 2–4 and 5–8 players, on **v0.3.32-1**.

## Studio patches

Changes to Question Studio cannot be `.buzzmod` files. They are in [**Patches**](Patches), for **v0.3.32-1** (and v0.3.31) on Windows:

- [**Studio Patches Manager**](<Patches/Studio Patches Manager>): adds **… → Studio patches…** to Question Studio, where each patch is switched on or off. It also adds the **Configure…** button for mods that are built from your own games. Copy the folder's contents into your BuzzPrepare folder, close Question Studio and run `Install-StudioPatches.bat`. `Uninstall-StudioPatches.bat` puts the original Studio back. After a Recomp update, install it again. The current version is 1.9; every patch below goes into `BuzzPrepare\patches\` and, except for Enhance All Clips, needs **v0.3.32-1**.
- [**Enhance All Clips**](<Patches/Enhance All Clips/README.txt>): makes generated question clips sound crisp in-game and evens out their loudness with the game's own. Copy the folder into `BuzzPrepare\patches\`.
- [**Player Profiles**](<Patches/Player Profiles/README.txt>): your saved players as cards with pictures. See their records, most used characters and skins, import them from an older game, and choose the look each one starts with. Also stops the game from swapping saved Character Roster Expansion characters.
- [**Question Export**](<Patches/Question Export/README.txt>): tick questions in the list, then export them as their own project or delete them in one step.
- [**Question Topics**](<Patches/Question Topics/README.txt>): write the topic line players see before a question in High Stakes and On the Spot.
- [**Big Packs**](<Patches/Big Packs/README.txt>): up to 5000 categories in one pack instead of 499. Changes a few bytes of the game and puts them back when switched off.

## Legacy mods

[**Legacy Mods (version 0.3.29)**](<Legacy Mods (version 0.3.29)/README.md>) holds all the earlier mods and the Buzz Mod Manager. They are final, work up to **v0.3.29**, and are no longer supported. Do not install them on newer versions.

Many of them have since been adapted into the Recomp and Question Studio.

## License

[MIT](LICENSE)
