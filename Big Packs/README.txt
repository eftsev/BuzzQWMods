BIG PACKS 1.0
=============

A Question Studio mod. While it's on, a pack may have up to 499 categories (main categories plus
subcategories) instead of 99.

Why
  Studio gives each custom pack a block of 100 category numbers (500-599, 600-699, ...) so several packs
  can be installed side by side. The game itself has no such limit: it stores category numbers up to 999,
  and its own question set uses about 306 categories in one pack. The numbers 500-999 are free for
  custom packs, so one pack can use up to 499 of them.

How to use it (e.g. the game's whole question set as one pack)
  1. Import the game's questions (the disc's PACK0100, e.g. GRCPACK0100.PAK).
  2. Set up your rounds.
  3. Build pack with category base 500 (or automatic numbering). The base plus the number of categories
     must stay below 1000, so with ~306 categories the base can be at most ~693.
  4. Other custom packs installed at the same time must not use the same numbers: remove test packs that
     sit in the 500-999 range (e.g. ones built with base 900), or Studio says there are no free numbers.

What it changes in Studio (all only while the mod is on)
  - Import of game questions keeps every category instead of stopping at 99.
  - The Categories window, merging projects, opening projects and Build pack accept up to 499.
  Studio patch: studio-big-packs-v0.3.27.patch (installed with the Mod Manager).

Notes
  - A project with more than 99 categories is refused by Studio while this mod is off (it stays as saved).
  - Test in the Recomp first: the game has run its own ~306-category pack, but not yet one pack this size
    next to it (all categories together approach 700).
