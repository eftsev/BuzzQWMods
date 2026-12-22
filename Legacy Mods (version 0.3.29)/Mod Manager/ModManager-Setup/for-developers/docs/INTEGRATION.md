# Buzz Mod Manager 0.2: notes for integrating it into the core project

## What the user gets

- `Install-ModManager.bat`, run from the BuzzPrepare folder, adds:
  - `BuzzModManager.exe`, a standalone Qt Widgets program that uses the folder's own Qt 6.8.3 DLLs;
  - an empty `addons\` folder;
  - the "Mod manager…" entry in Question Studio's `···` menu.
- For the menu entry, the installer swaps in a Studio built from the same release (v0.3.27, revision 5935311)
  with `studio-patch/apply_studio_patch.py` applied. It does that only when the existing
  `BuzzQuestionStudio.exe` has the SHA-256 of the original v0.3.27 build. The original is kept as
  `BuzzQuestionStudio.exe.before-modmanager`.
- `Uninstall-ModManager.bat` does three things, in this order:
  1. turns every mod off (`BuzzModManager.exe --turn-off-all`), so the game files are back to the originals;
  2. restores the original Studio;
  3. removes the exe. It asks before deleting `addons\`.

## Mods

Each mod is a folder in `addons\`, for example `addons\Character Roster Expansion\`:

| file | what it is |
|---|---|
| `mod.json` | id, name, the game copies it needs (title IDs and the archives they must hold), the base game |
| `recipe.bmm` | how to rebuild every file of the mod from those copies (see below) |
| `config.json` | the user's paths (written by Configure) |
| `files\<archive>\<entry>` | the built files, e.g. `files\disc\PS3_GAME\USRDIR\GAME\GLOBAL.PAK\Global\GRAPHICS\...` |
| `addon_manifest.json` | build result |
| `original\`, `applied.json` | while the mod is on: the game's original archives and what was changed |

`addons\addons.json` lists the mods that are on.

### Recipes (`tools/make_mod.py`)

A recipe is made from a finished install by diffing it against untouched game files. Each changed or new
archive entry becomes a list of operations:

- **COPY**: bytes from an entry of one of the user's game copies, or of their own Buzz! Quiz World files
  (`source: "game"`, paths relative to `game/runtime`, `{title}` = the title ID).
- **ADD**: bytes that exist in no game. Here that means converted geometry, textures and animation;
  they're stored zlib-compressed.

Every source entry and every rebuilt entry carries a SHA-1. A build therefore fails with a clear message if
a copy differs, and it can only produce the exact files that were tested in game.

For the roster mod:
- 9205 entries, 405 MB built;
- the mood lines (per-character `comments.dat`/`speechinfo.clu`) and the new character names (`NAMEDTEXT`) are in
  all 5 languages' archives. Without them the new characters have no mood animations;
- the 10 voice packs and the script changes come entirely from the user's copies;
- `GLOBAL.PAK` takes 60 of its 281 MB from them, the rest is converted data;
- `recipe.bmm` is 214 MB.

### On and Off

The v0.3.27 recomp doesn't load `addons\` yet. So **On** writes the built files into the game's own
archives, the same way the original tools did:
- entries are appended with 16-byte-aligned data and the central directory is rewritten;
- before an archive is changed, its original end (the central directory onward, a few MB at most) is saved in
  `original\<path>.end`. Nothing before that point is touched;
- new archives (the `CHRSND*.PAK` voice packs) are created.

**Off** cuts each archive back to its original length, writes the saved end back (SHA-1 checked) and deletes
the created archives. Tested: after On, the archives' entries are
identical to the hand-installed game; after Off, every game file is byte-identical to before.

`GLOBALSCRIPTS.SDAT.dec` is the runtime's plaintext cache of the update scripts (`edat_resolve`). It's used
while it's newer than the `.SDAT`, so it is patched like the others. It only exists after the game has
started once; the Mod Manager says so if it's missing.

### When the recomp gets native add-on loading

The proposal from `DESIGN.md` still applies:
- **Files:** read `addons\addons.json`; look up GLOBAL/GLOBALSCRIPTS paths in `addons\<mod>\files\...`
  first, then the PAK.
- **Shared files:** merge them in memory.

Then On/Off would only edit `addons.json` (step-built mods already work that way) and nothing in `game\`
would change.

## Studio menu entry

- **`studio-patch/apply_studio_patch.py <repo>/studio`:** inserts the menu code after "Media engine (FFmpeg)"
  and adds 4 strings to the 15 `.ts` files. With it, v0.3.27 passes its 6 ctest suites.
- **`studio-patch/README.md`:** has the snippet itself.

## Building the Mod Manager

`source/` contains:
- `main.cpp`: UI and jobs;
- `sources.cpp`: folder/ISO 9660 reading, PARAM.SFO and ZIP reading, with the leading padding of Buzz PAKs
  allowed for;
- `recipe.cpp`: build, apply and remove, plus the stored-ZIP writer.

You need Visual Studio 2022 and Qt 6.8.3 msvc2022_64:
`powershell -ExecutionPolicy Bypass -File build.ps1 -QtPrefix C:\Qt\6.8.3\msvc2022_64`.

Options:

| option | what it does |
|---|---|
| `--project <dir>` | the BuzzPrepare folder to work on |
| `--turn-off-all` | turn every mod off (the uninstaller uses it) |
| `--set <id> on\|off` | turn one mod on or off |
| `--configure <id>` | open that mod's Configure window |
| `--advanced` | open the Advanced section |
| `--build`, `--pkg` | click Save & Build / Build PKG |
| `--toggle <id>` | click the mod's On/Off switch |
| `--screenshot <png>` | save a screenshot |
| `--quiet` | don't show error windows |

## Mod Manager 0.3 (2026-12-14): Studio mods and script mods

Besides recipe mods, `mod.json` can now describe two simpler kinds. Neither needs Configure or a build.

**Studio mods** (`"type": "studio"`) change nothing in the game.
- Switching one on only adds its id to `addons/addons.json`.
- Question Studio shows that mod's features while the id is listed. See `studio-patch/mods`.

**Script mods** (`"scripts": {...}`) wrap some of the game's own Lua scripts when they are turned on:

```json
"scripts": {
  "suffix": "norepeat",
  "archives": [
    {"path": "disc/PS3_GAME/USRDIR/GAME/GLOBALSCRIPTS.PAK"},
    {"path": "dev_hdd0/game/{title}/USRDIR/Patched/GLOBALSCRIPTS.SDAT.dec", "optional": true,
     "needs": "dev_hdd0/game/{title}/USRDIR/Patched/GLOBALSCRIPTS.SDAT"}
  ],
  "library": {"entry": "Global/SCRIPTS/buzznorepeat.clu", "source": "lua/buzznorepeat.lua",
              "global": "BuzzNoRepeat", "hook": "install"},
  "wrap": [{"entry": "Global/SCRIPTS/quizsupportcode_rounds.clu"}]
}
```

For every wrapped entry the archive gets two entries:
- `<name>_<suffix>.clu`: the game's original bytecode, read from the player's own file;
- the original name: a Lua source wrapper (the game's `IncludeScript` compiles source too). It runs:
  `IncludeScript('<name>_<suffix>')`, then the library once, then `<global>.<hook>()`.

Turning a script mod on:
- It refuses a script that is no longer bytecode, which means another mod already wrapped it.
- It needs the `.dec` cache whenever the update's `.SDAT` exists.

**Several mods.** Each mod that is on keeps the original end of every archive it changed, plus the order it went
on (`applied.json` → `order`).
- Turning a mod off first takes off the mods that went on after it, then puts them back on.
- `--turn-off-all` goes newest first.
- Tested with the roster and Multiple Categories: back to byte-identical game files.

## Mod Manager 0.3.1 (2026-12-14): script mods share scripts; leftovers are cleared

- **Several script mods can wrap the same script.** Before, turning a script mod on failed when one of its scripts
  was already a wrapper ("was already changed by another mod. Turn that mod off first."). Now, if the wrapper belongs
  to a mod that is on, the new wrapper keeps it as its "original": the wrappers chain (newest outside) and every
  mod's hook runs. Turning a mod off still takes the mods turned on after it off and back on, so the chain is rebuilt
  without it.
- **Leftovers.** Each mod remembers what to take off in its own folder (`applied.json`, `original/`). If a mod
  folder is replaced (a new version copied over it) or deleted while the mod is on, that record is gone and its
  wrappers stay in the archives with no owner; every later "Turn on" then failed. Wrappers name their mod in their
  first line, so turning a script mod on now looks for wrappers of mods that aren't on. If there are any, every mod
  that is on comes off (newest first; cutting the archives back usually removes the leftovers too), what is still
  left is put back from the originals the wrappers kept (their kept copies and libraries are dropped from the
  archive's directory), and the mods go back on (oldest first). The log lists what was cleared.
- Tested on a copy of the game:
  - a replaced folder with other mods underneath;
  - a replaced folder with nothing underneath (the archives then hold the original scripts by name and content,
    plus unused bytes);
  - two mods wrapping the same script, turned on and off in both orders;
  - turning everything off gives the original files.

## Mod Manager 0.3.2 (2026-12-16): game-file mods

**Game-file mods** (`"gameFiles": [...]`) replace whole files of the game folder (the folder
holding `runtime\`), such as a fixed `BuzzQuizWorldRecomp.exe` and its `game-build.json`, whose
`exe_sha256` the launcher checks. Only `BuzzQuizWorldRecomp.exe` and `game-build.json` may be named.

```json
"gameFiles": [
  {"name": "BuzzQuizWorldRecomp.exe", "from": "BuzzQuizWorldRecomp.exe",
   "original": "<sha256 of the game's file it replaces>", "sha256": "<sha256 of the mod's file>"}
]
```

- On: every file is checked first. The mod's file must match `sha256`; the game's file must match
  `original`, so a mod made for one runtime never goes on over another (after a runtime update it
  refuses, rather than putting an old runtime back). Then each original is copied to
  `<addon>/original/game/`, recorded in `applied.json` (`"game": true`), and the mod's file goes in
  through a checked temporary copy.
- Off: a file that is still the mod's version gets its backed-up original back (checked against
  `original`); a file that was replaced meanwhile (a runtime update) is left as it is.
- They don't touch the archives, so they come off and go on without taking other mods off.
- First one: `Runtime Fix - Edge PushBuffer` (8-player Pie Fight freeze; see its README.txt).
