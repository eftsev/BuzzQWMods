BIG PACKS 2.0
=============
For Buzz! Quiz World PC v0.3.32-1 with Studio Patches Manager 1.2 or later.

While it is on, one pack may have up to 5000 categories (main categories plus subcategories) instead of 499.

What it changes
  - Question Studio: the limit in imports, the Categories window, merging, opening projects and Build pack.
  - The game: it accepts category numbers up to 9999 instead of 999. The switch changes 12 bytes of
    game\BuzzQuizWorldRecomp.exe (and its checksum in game-build.json). Off puts them back exactly.

Switching
  Close the game first. It can take up to about 25 seconds.
  A game update removes the change. Turn the patch off and on again; it refuses a version it doesn't know.

Good to know
  - Packs that fit in the numbers 500-999 still use those, so they work everywhere.
  - Packs above 499 categories only work on a game with this patch. A PS3, RPCS3 or another PC without it
    ignores the categories above the limit. Saving such a pack as a PKG is refused.
  - A project with more than 499 categories does not open while the patch is off. It stays as saved.
  - Main categories make the game start slower, subcategories much less. Measured on one PC, start to menu:
    no pack 25 s; 240 main (480 in all) 39 s; 10 main (5000 in all) 78 s; 500 main (1000 in all) 99 s;
    1000 main (2000 in all) over 4 minutes. So put many subcategories under few main categories.
