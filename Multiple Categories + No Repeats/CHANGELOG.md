# Multiple Categories + No Repeats: changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311), from my copy of the project (made from
v0.3.19). It has two halves that belong together, and both are active only while the mod is **on**.

## 1.0 (2026-12-14)

### Added: questions in several categories (Question Studio)

- **"Also in"** under Subcategory in the question editor.
  - **+ Category** adds the question to more categories: Quiz World ones or your own.
  - Each extra category shows as a chip; click its **×** to remove it.
- The category list on the left counts a question in each of its categories, and filtering by a category shows
  those questions too.
- **Build pack** puts a **copy** of the question in each further category's question file.
  - Every copy keeps the **same narration number** as the original.
  - A shared question without its own narration still gets its own (silent) number, so it can be told apart from
    the others.
- Saved in the project as `"also_in": [{"subject": …, "category": …}]`.
  - The field is kept even while the mod is off.
  - While the mod is off, Studio doesn't show it and doesn't build the copies.
- The pairs follow category changes:
  - a pair is dropped when its custom category is deleted;
  - pairs are remapped when a project with custom categories is imported;
  - the question's own pair and duplicates are removed.

**Why:** many questions fit more than one category, for example a film-music question in Music and in Movies.
Without this the question had to be duplicated by hand.

### Added: a question at most once per match (the game)

**The problem.** The game only avoids repeats *within one question file*. Once both categories of a shared
question are played in a match, the copy could be asked again.

**What the mod does.**
- When the mod is turned on, the Mod Manager wraps two of the game's own Lua scripts in
  `GLOBALSCRIPTS.PAK` and in the update's `Patched/GLOBALSCRIPTS.SDAT.dec`: `quizsupportcode_rounds` and
  `quizsupportcode_startend`.
- Each wrapper:
  1. runs the original script, kept unchanged as `<name>_norepeat.clu`;
  2. loads `buzznorepeat.clu` (Lua source, in `lua/buzznorepeat.lua`).
- `SetQuestionForCurrentIteration` is wrapped. When a narration number was already asked in this match, it draws
  again with the round's own `SetQuestionIntoCacheForCurrentIteration`:
  - only a question of the same resource type is accepted, because the round chose its presentation for that type;
  - at most 12 tries.
- Starting or ending a game clears the list.
- The shared silent clip of questions without narration (pack × 100000) never counts as a repeat.
- Every game function is type-checked first, because a Lua error ends the game. If one is missing, the game
  stays unchanged.

**Turning it off.** The Mod Manager puts the original archive ends back, byte for byte. Nothing from the game
ships with the mod: the wrappers are made from the player's own files when the mod is turned on.

**Why a script mod.** In my copy this logic is C++ in the port (`frontend_policy.cpp`, `BUZZ_ONCE_PER_GAME`), so
it needed a rebuilt game exe. As a script mod it works on the released v0.3.27 exe without recompiling. It would
also work in RPCS3 or on a PS3, as it only changes game data.

### For the developer

- **Studio:**
  - `document.h/.cpp`: `Question::alsoIn`, `cleanAlsoIn`, `alsoInFromJson`;
  - `controller.cpp`: list and filter counts, `updateCurrent("also_in")`, category remap and cleanup;
  - `pack_builder.cpp`: copies, shared narration numbers. Uses the new `BuildRequest::alsoInCopies`, which the
    controller sets from `studio::modOn("multi-category")`;
  - `main_window.cpp`: the "Also in" row.
- **Tests:**
  - `builder_test`: `writesACopyForEachFurtherCategory`, `ignoresFurtherCategoriesWhileTheModIsOff`;
  - `ui_test`: `multiCategoryModShowsFurtherCategoriesOnlyWhileOn`.
- **Game:**
  - `mod.json` → `"scripts"` (the Mod Manager 0.3 script-mod format);
  - `lua/buzznorepeat.lua`.
- **Testing done** on a vanilla v0.3.27 copy:
  - on, off, and on again;
  - stacked with Character Roster Expansion (roster turned on after this mod, then this mod turned off: the
    roster was taken off and put back automatically);
  - all off, then uninstall: all 35 game files byte-identical to the originals.
- **Lua logic** was tested with LuaJIT and stand-ins for the game's functions:
  - a repeat is redrawn and the resource type is kept;
  - the silent clip doesn't count;
  - a new game clears the list;
  - the scripts can be loaded again without wrapping twice.
- **Not yet tested in the game itself.**
