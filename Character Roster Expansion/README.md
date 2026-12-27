# Character Roster Expansion

Adds the characters and costumes of Buzz! Quiz TV and Buzz! The Ultimate Music Quiz to Buzz! Quiz World, with their voices and round animations (Pass the Bomb, Pie Fight, Over the Edge).

**The download contains no game data.** It is conversion code: your PC builds the characters from your own games, and every built file is checked against the version that was tested.

## You need

- Buzz! Quiz World Recomp **v0.3.32-1** (or v0.3.31) on 64-bit Windows 10 or 11, prepared with Quiz World BCES00647 and started once
  - not v0.3.31-1, v0.3.31-2 or v0.3.32: Studio Patches Manager doesn't know those Question Studio versions, so there would be no Configure button. Update to v0.3.32-1.
- [Studio Patches Manager](<../Patches/Studio Patches Manager>) from this page. It adds the **Configure…** button to Question Studio. Install the current one again after updating the Recomp: the update brings its own Question Studio.
- Your own copies of all three games, as folders that contain `PS3_GAME` or as decrypted `.iso` files:
  - Buzz! The Ultimate Music Quiz, Europe, BCES00831
  - Buzz! Quiz TV, Europe, BCES00303
  - Buzz! Quiz TV, USA, BCUS98145
- About 4 GB of free space, and internet the first time (about 70 MB: Python, numpy, scipy and Pillow, kept in the mod's own folder)

## Install

1. Close the game. Open Question Studio, then **… → Mods**.
2. **Install .buzzmod…** and choose `CharacterRosterExpansion.buzzmod`. Download the file from this page: Question Studio's own GitHub list refuses mods with a Configure button.
   - If the other Character Roster Expansion (`eftsev.character-roster`, from mario910's catalogue) is installed, turn it off first. The two can't be on together.
3. Press **Configure…** beside the mod, choose the three games and press **Save & Build**. It takes a few minutes.
4. Start the game.

**Enable / disable** and **Uninstall** in the same window put the original game files back. If you switch the mod in the game's own menu, the characters follow the next time you open Studio's Mods window.

Do not share the files built on your PC (`mod-setup` in the runtime folder): they contain data from your games.

## What is original and what is adapted

Most models, textures, animations and voices are converted from your discs. These parts are not one-to-one copies:

- **Cream (Pie Fight):** for characters from Quiz TV, whose cream is flat and painted on, 3D cream is generated from its outline.
- **Soot (Pass the Bomb):** Music Quiz characters get a generated soot layer and mask.
- **Skeletons:** Quiz TV skeletons are reduced to Quiz World's joint limit.
- **Round animations:** where a character has no animation for a round, another character's is fitted to its skeleton. Hands and props can look slightly off in places.
- **Materials:** rebuilt from Quiz World's own, so colours and shine can differ a little from the original games.
- **Voices:** where a character has no line for a moment, another of its own lines is used.

## Tested

The full build, on/off and restore were tested on one Windows PC with the three editions above. In the game, the characters and costumes were checked in the selection screens and some of them on stage. Other disc editions will probably be refused.

`source` has the code. [MIT](../LICENSE).
