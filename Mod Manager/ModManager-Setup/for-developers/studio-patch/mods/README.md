# Question Studio: the Studio parts of the mods

`studio-mods-v0.3.27.patch` applies to Studio v0.3.27 (revision 5935311) *after* the "Mod manager…" entry
(`../apply_studio_patch.py`). Apply it from the repository root:

    git apply --ignore-whitespace studio-patch/mods/studio-mods-v0.3.27.patch

It adds `src/mod_features.h/.cpp`: `studio::modOn(id)`, which is true while the Mod Manager lists the mod as on in
`<Studio folder>/addons/addons.json`. Every change below is behind that check. With no Mod Manager, or with the mod
off, Studio behaves as released, and all original tests still pass unchanged.

| mod id | Studio changes | details |
|---|---|---|
| `studio-cleanup` | trimmed `···` menu, Categories view, round setup as step 1 of Build pack | `Studio Cleanup/CHANGELOG.md` |
| `multi-category` | "Also in" categories, one copy per category in the pack (`BuildRequest::alsoInCopies`) | `Multiple Categories + No Repeats/CHANGELOG.md` |
| `refined-media` | narration Import/Export, music Add/Change/Export/Remove, folder export/import of clips | `Refined Media + Import-Export/CHANGELOG.md` |
| `round-fix` | all 11 round types in the round setup, settings per round (question kinds, gradual answers) written to the pack as `Generated/RoundFix` (`BuildRequest::roundSettings`); the game part is the RoundFix script mod | `RoundFix/CHANGELOG.md` |
| `eight-player-rounds` | Pass the Bomb in the 5 to 8 player round setup (the game part is the 8-Player Rounds script mod) | `8-Player Rounds/CHANGELOG.md` |
| `host-voice` | BuzzToolkit host voice (by HandyLemons): generation with takes, `[pause]`, per-question pronunciation, training | `HostVoice + Training (by HandyLemons)/CHANGELOG.md` |

Tests:
- `BUZZ_STUDIO_MODS=<id,id>` stands in for addons.json;
- `ui_test` has 11 new mod tests;
- `builder_test` has 3;
- `controller_test` has 3;
- `document_test` has 4.

Built and tested with Qt 6.8.3 / MSVC 2022: all 6 ctest suites pass.
