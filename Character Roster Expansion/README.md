# Character Roster Expansion

Adds up to 14 characters to Buzz! Quiz World, taken from your own copies of Quiz TV and Ultimate Music Quiz.

> **Preview: this does not work with v0.3.31.** It needs Mod API 5, which is still [being added](https://github.com/mario910/buzz-quizworld-recomp/pull/90) to Buzz! Quiz World Recomp. On v0.3.31 the installer says "unsupported API". Wait for the next game version. If API 5 changes before then, this file will be updated.

This is mario910's API 5 port of my Character Roster Expansion 1.0. For v0.3.29 and earlier, use the [legacy version](<../Legacy Mods (version 0.3.29)/Character Roster Expansion>).

## What you need

- A version of the game and Question Studio with Mod API 5, prepared from Quiz World **BCES00647** with its update
- [recipe.bmm](https://media.githubusercontent.com/media/eftsev/BuzzQWMods/a7e0238b9459b8acd22524dcd4856d5e6b469c6c/Legacy%20Mods%20(version%200.3.29)/Character%20Roster%20Expansion/recipe.bmm) (214 MB)
- At least one of these games, as a decrypted ISO or an extracted folder:

| Your games | Characters |
|---|---|
| Quiz TV Europe (BCES00303) | Stevie, Nerd, ActionGirl, Gina, Ash, Napoleon, CaveGirl |
| Ultimate Music Quiz (BCES00831) | RobotSuit, Razor, Ballerina, General |
| Both of the above | All 11, plus Vampire |
| Both, plus Quiz TV USA (BCUS98145) | All 14, with Pelvis and Sakura |

Quiz TV USA alone adds nothing.

## Install

1. If you used the old version of this mod, undo it first.
2. Install [CharacterRoster.buzzmod](CharacterRoster.buzzmod) in **Mods**. Leave it switched off for now.
3. In Question Studio, open **… → Mods**, select the mod and start its Studio action.
4. Choose `recipe.bmm` and your games. For an extracted game, choose its `PS3_GAME/PARAM.SFO`.
5. Save the `.buzzresources` file and accept its installation.
6. Switch the mod on and restart the game.

Keep the `.buzzresources` file to yourself: it contains data from your games. The mod itself contains none.

## Tested

With a build of the API 5 branch (commit `598cad5`) on Windows: all 14 characters converted from the three games above and appeared in the character list. A game was started with RobotSuit. Sound was not checked.

## Credits

Original mod by eftsev. API 5 port by [mario910](https://github.com/mario910/buzz-mods/pull/2). [MIT](source/LICENSE.txt)
