# Question Studio: the Studio parts of the mods

`studio-mods-v0.3.27.patch` applies to Studio v0.3.27 (revision 5935311); the `*-v0.3.29.patch` files are the same changes rebased onto Studio v0.3.29 (revision e992c9c), applied in the same order (`git am`) *after* the "Mod manager…" entry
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
| `round-fix` | all 11 round types in the round setup, settings per round (question kinds, gradual answers) written to the pack as `Generated/RoundFix` (`BuildRequest::roundSettings`) and, since RoundFix 1.3, also as named texts `BuzzRoundFix_p<N>PackGame4p/8p` that the quiz scene's Lua state can read (separate patch, applied last: `studio-round-fix-named-settings-v0.3.29.patch`); the game part is the RoundFix script mod | `RoundFix/CHANGELOG.md` |
| `eight-player-rounds` | Pass the Bomb in the 5 to 8 player round setup (the game part is the 8-Player Rounds script mod) | `8-Player Rounds/CHANGELOG.md` |
| (tool mods) | **Tools from mods** (`src/studio_tools.*`): a mod whose `mod.json` has `"studioTool"` gets a `···` menu entry while it is on; Studio opens a window (text, optional checklist from the script, Save as…) and runs the mod's own Python script, showing its progress (JSON lines on stdout). The mod's code stays in its folder: no new Studio per tool mod. First user: `modpack-builder` (ModPack Builder for RPCS3/PS3, `modpack_builder.py`). Separate patch, applied after this one: `studio-tools-v0.3.27.patch` | `ModPack Builder for RPCS3-PS3/README.txt` |
| `pack-pkg` | **PKG option for Build pack**: "Save PKG (RPCS3/PS3)" as a third destination (`BuildRequest::savePkg`, `src/ps3_pkg_export.*`: game key from the EBOOT, free-license EDAT, debug PKG), and Import opens such PKGs. Two patches: `studio-question-pack-keys-v0.3.27.patch` (import; first written for the removed `question-pack-pkg` exporter mod) after the tools patch, and `studio-pack-pkg-v0.3.27.patch` after the big-packs patch | `PKG Option for Build Pack (RPCS3-PS3)/README.txt` |
| `big-packs` | up to 499 categories per pack (500–999) instead of 99: import, project load, Categories window, merge, Build pack (`studio::maxPackCategories()`). Separate patch, applied after the question-pack-keys patch: `studio-big-packs-v0.3.27.patch` | `Big Packs/README.txt` |
| `host-voice` | BuzzToolkit host voice (by HandyLemons): generation with takes, `[pause]`, per-question pronunciation, training | `HostVoice + Training (by HandyLemons)/CHANGELOG.md` |

Tests:
- `BUZZ_STUDIO_MODS=<id,id>` stands in for addons.json;
- `ui_test` has 11 new mod tests;
- `builder_test` has 6;
- `controller_test` has 3;
- `document_test` has 4.

Built and tested with Qt 6.8.3 / MSVC 2022: all 6 ctest suites pass.
