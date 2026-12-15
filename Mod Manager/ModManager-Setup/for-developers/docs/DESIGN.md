# Buzz Mod Manager — design notes

Living document. Add new notes at the end under "More notes".

## Decisions (2026-12-14)

- The Mod Manager is a **standalone program** (`BuzzModManager.exe`). It uses the
  Qt 6.8.3 DLLs that every BuzzPrepare folder already ships, so it runs in any
  project copy (vanilla or modded) with no changes to the Studio or recomp.
- Question Studio: the `···` tools menu gets a **"Mod manager…"** entry that opens it
  (VOICE build). For the original developer's core there is a small source patch
  (`studio-patch/`).
- Installer: `Install-ModManager.bat` copies the program into any BuzzPrepare folder.
  It never touches the game, the Studio or GLOBAL.PAK.
- First version = UI + paths + install: the full screens, path validation (JB folder,
  decrypted ISO, encrypted-ISO warning), the addons/ layout and the toggle contract.
  The character converter (the "portability" step) plugs into the Save & Build
  steps as it gets ported.

## Original notes (conversation, saved verbatim)

So mod screen with an on off toggle, a configure button. A screen appears to set the path of the 3 games (UMQ BCES00831, QTV EU BCES-00303, QTV USA BCUS-98145. A save changes to validate paths and create the mod in the "addons" folder. An advanced button there that opens some more screen on the bottom with a button build pkg with
  a description to use on PS3 / RPCS3. Is this a good design?

▸ Thought for 4s, 442 tokens

  Yes, that is a really clean, intuitive design. It keeps the main Mod Manager uncluttered while giving advanced/PS3 users everything they need without needing a separate app.

  Three small UX details will make it feel rock-solid:

  1. Status on the On/Off toggle: If the mod hasn't been built yet, show a clear status like "Setup required" and either disable the On toggle until it's built or automatically open Configure when they try to turn it on.
  2. "Save & Build" + Progress indicator: Since extracting and converting assets from 3 game dumps takes a little time (unlike a normal settings save), naming the button "Save & Build" and showing a simple progress bar/status message keeps users from thinking the window froze.
  3. Base game path in "Advanced → Build PKG": Remember that building a .pkg also needs the base Buzz! Quiz World files (ContSel.ete / GLOBALSCRIPTS) to patch onto. Inside the Recomp, you can auto-fill that from the Recomp's own prepared game/ folder, with an optional browse
  field in case someone runs it standalone for a different region/update.

  Otherwise, the flow is spot-on.

────────────────────────────────────────────────────────────
> Yes I agree with all your takes. Clarification. What would be created in the addons folder and how will the recomp act? would it take the addons files instead of the source files?

▸ Thought for 6s, 678 tokens

  Here is exactly what lives in addons/ and how the Recomp handles it:

  1. What gets created in addons/<your_mod>/

  Only new data—none of the base shared files:

  • addon_manifest.json — tells the Recomp what to append (new character UIDs, new costume slots, portrait names/hashes).
  • files/ (or addon.pak) — only the newly converted character/costume assets (BZ3_CONTESTANTS/.../*.emo/.ete/.ema/.esh/.ean/.esc) and brand-new character scripts (character_<uid>.clu).
  • portraits/ — only the new .GTF portrait images.

  (There is no GLOBAL.PAK, GLOBALSCRIPTS.PAK, ContSel.ete, or characterlist.clu inside addons/.)
  ──────
  2. How the Recomp acts when the mod is ON

  It handles new files and shared files in two different ways:

  • For new files (or any file override):
  The Recomp checks enabled addons/ folders first, then falls back to the base GLOBAL.PAK / GLOBALSCRIPTS.PAK.
      • When the game asks for Stevie1.emo or Overlord4.emo, the Recomp loads it from addons/.
      • When the game asks for any original file (existing characters, stages, audio), it's not in addons/, so the Recomp loads the untouched base file as normal.
      • (If a mod ever intentionally includes a file with the same path as a base file, addons/ wins over the source file.)
  • For shared files (ContSel.ete, characterlist.clu, existing character_<uid>.clu, quizsupportcode_*.clu):
  The Recomp does not swap them with a file from addons/. Instead, at launch, it takes the base source file, merges every enabled mod's additions into memory (or a cache/ folder), and hands that merged version to the game instead of the raw base file.
  ──────
  3. When the mod is toggled OFF

  The Recomp ignores addons/<your_mod>/ and skips merging it—so the game immediately runs from the untouched base files again.

> Will the mod search for JB Folders or iso ps3 games?

● Explored 2 files (tvcommon.py, tvsource.py) (ctrl+o to expand)

▸ Thought for 6s, 606 tokens

  Right now, your scripts in Backups/state-2026-12-12-after-tvbomb/character_tools/tvcommon.py and Backups/state-2026-12-12-after-tvbomb/character_tools/tvsource.py read JB folders (.../PS3_GAME/USRDIR/GAME/GLOBAL.PAK).

  For your Configure screen, here is the practical breakdown between JB Folders and .iso:

  1. JB Folders (Recommended as the baseline)

  • Works out of the box: Your Python code already reads GLOBAL.PAK directly with zipfile.ZipFile—no extra tools, no decryption, and no PS3 keys needed.
  • Best compatibility: You can accept either the game's root JB folder (and auto-find PS3_GAME/USRDIR/GAME/GLOBAL.PAK) or a direct GLOBAL.PAK file.

  2. .iso PS3 Games (Optional, with one catch)

  PS3 .iso files come in two forms:

  • Decrypted .iso: Just a standard ISO filesystem. Your Python builder can read PS3_GAME/USRDIR/GAME/GLOBAL.PAK straight out of it (e.g., using a pure-Python ISO library like pycdlib) with no keys required.
  • Encrypted .iso (e.g., Redump): Requires PS3 disc decryption keys. Your standalone modpack should not ship PS3 keys, so either:
      • Tell users to decrypt/extract encrypted ISOs to a JB folder first, or
      • If integrated into the Recomp tool, let the Recomp's own disc/prep layer (which already has disc handling in build-files/preparation/src/disc.cpp) extract GLOBAL.PAK from the ISO before handing it to your builder.


  Recommendation

  Support JB Folders + Decrypted .iso directly in your builder, and show a clear message if an encrypted .iso is selected (telling the user to decrypt it first with decryption key
).

## More notes

(add here)
