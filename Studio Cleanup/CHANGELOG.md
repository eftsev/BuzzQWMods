# Studio Cleanup (removed and changed features): changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311). It is the first of a series of mods that show
what changed in my copy of the project (made from v0.3.19) compared with the released one. **Question Studio only**:
the game and its files are not touched. Everything below happens only while the mod is **on**. With it off,
Studio is the released v0.3.27 (plus the "Mod manager…" menu entry).

## 1.2 (2026-12-14)

- The **Generate speech** button under the question's narration is hidden too. It opened the Windows/eSpeak voices
  and OmniVoice; with the host voice (the **HostVoice + Training** mod), narration comes from **Host voice…** in the
  same place. **Import…** still attaches a recording.
- Test: `ui_test` `cleanupModHidesGenerateSpeech`.

## 1.1 (2026-12-14)

- **Generate voice** no longer offers **OmniVoice…** either, so OmniVoice is gone from Studio while the mod is on.
  With the **HostVoice + Training** mod on, that window offers **Host voice (BuzzToolkit)…** in its place.
  **Why:** in my copy the host voice replaced OmniVoice. Version 1.0 hid only the menu entry, which left a way
  back to OmniVoice that I don't use.
- Test: `ui_test` `generateSpeechOffersHostVoiceInsteadOfOmniVoiceWithTheMods`.

## 1.0 (2026-12-14)

### Removed from the `···` menu

| entry | why |
|---|---|
| **OmniVoice…** | I narrate with a different engine (BuzzToolkit host voice, a later mod). In 1.0 it was still reachable from **Generate voice** in the question editor (removed in 1.1). |
| **Assign categories after import…** | After an import I sort questions in the editor and in the Categories view; I never used the separate step. |
| **Recover game media** | I don't use it. The warning-bar button in the editor and the automatic recovery when building a pack still work as before. |
| **Improve media quality…** | I don't use it. The per-question upscale hint in the editor is unchanged. |
| **Questions that need media** | Same reason as above. |

Only the menu entries are hidden: the code behind them is unchanged.

### Moved

| what | before | now | why |
|---|---|---|---|
| **Pack categories** | a dialog from the `···` menu (and "Custom categories…") | a main view: a bar under the header switches between **Questions** and **Categories**. "Custom categories…" opens the view. | Categories are a main part of making a pack. As a page they stay visible next to the questions instead of blocking the window. |
| **Round plans** | a dialog from the `···` menu | **step 1 of Build pack**: Build pack (button, menu, import wizard) opens the round setup first, then "Next: build pack" opens the build window | You always set rounds right before building, so it became part of building. |

### Changed details

- **Categories view.**
  - It has **Save categories** and **Discard changes** buttons instead of Cancel/Save.
  - If you leave the view, build, or close Studio with unsaved edits, Studio asks whether to save them.
  - While it has no unsaved edits, the view follows the project (open, undo).
- **Round setup:**
  - The title is "Build pack — step 1 of 2: rounds", with a short explanation.
  - The mode tabs read **"2 to 4 players"** and **"5 to 8 players"** instead of "Up to 4 / Up to 8 players", because solo has its own tab.
- **Styles** for the view bar and the round setup tabs. They apply only to these widgets.

### For the developer

- Source: `src/mod_features.h/.cpp` (`studio::modOn("studio-cleanup")`, which reads `addons/addons.json`).
- Changes in `main_window.cpp/.h`:
  - `buildViewBar`, `setMainView`, `buildCategoriesPage`, `leaveCategories`, `startBuild`, `applyModFeatures`;
  - `openRoundPlans(bool beforeBuild)`;
  - the `cleanupHidden` menu entries.
- 13 strings in all 15 catalogs. They are shared with the Multiple Categories mod.
- Tests: `tests/ui_test.cpp`:
  - `cleanupModTrimsTheMenuOnlyWhileOn`
  - `cleanupModStartsBuildWithTheRoundSetup`
  - `cleanupModShowsCategoriesAsAView`
- The released behaviour is kept intact while the mod is off: all original tests still pass unchanged.
- Studio applies a mod switched in the Mod Manager when its window is activated again.
