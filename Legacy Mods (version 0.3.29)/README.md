# Buzz! Quiz World Recomp — Mod Manager & Mods

> **Legacy: final version, no longer supported.** These mods and the Buzz Mod Manager are for Buzz! Quiz World Recomp **up to v0.3.29**. Do not install them on newer versions. Newer mods are listed on the [main page](../README.md).

A collection of add-on mods and the **Buzz Mod Manager** for **Buzz! Quiz World Recomp v0.3.29** (v0.3.27 is still supported by the Mod Manager and every mod except the latest 8P Pie Fight Fix).

---

## Contents

1. [Buzz Mod Manager (v0.3.2)](#1-buzz-mod-manager-v032)
2. [Quick Start](#2-quick-start)
3. [Included Mods](#3-included-mods)
   - *Game + Question Studio Mods*
     - [Character Roster Expansion (v1.0)](#character-roster-expansion-v10)
     - [RoundFix (v1.3)](#roundfix-v13)
     - [8-Player Rounds (v0.17)](#8-player-rounds-v017)
     - [8P Pie Fight Fix (v1.0)](#8p-pie-fight-fix-v10)
     - [Multiple Categories + No Repeats (v1.0)](#multiple-categories--no-repeats-v10)
     - [No Answer = Wrong Answer (v1.0)](#no-answer--wrong-answer-v10)
   - *Question Studio-Only Mods*
     - [Studio Cleanup (v1.2)](#studio-cleanup-v12)
     - [HostVoice + Training by HandyLemons (v1.0)](#hostvoice--training-by-handylemons-v10)
     - [Refined Media + Import/Export (v1.0)](#refined-media--importexport-v10)
     - [Big Packs (v1.0)](#big-packs-v10)
     - [PKG Option for Build Pack (RPCS3/PS3) (v1.0)](#pkg-option-for-build-pack-rpcs3ps3-v10)
   - *Question Studio Tools*
     - [ModPack Builder for RPCS3/PS3 (v0.4)](#modpack-builder-for-rpcs3ps3-v04)
4. [Recommended Loadout & Notes](#4-recommended-loadout--notes)

---

## 1. Buzz Mod Manager (v0.3.2)

**Buzz Mod Manager** (`BuzzModManager.exe`) installs into your `BuzzPrepare` folder and lets you configure, build, and toggle mods on or off without permanently modifying your base files.

### What It Does

- **Adds `BuzzModManager.exe` and an `addons\` folder** to your `BuzzPrepare` directory (reusing the Qt 6.8.3 DLLs already present in `BuzzPrepare`).
- **Integrates into Question Studio:** When your `BuzzQuestionStudio.exe` matches the v0.3.29 or v0.3.27 release (checked by SHA-256), the installer adds **"Mod manager…"** to Question Studio's `···` menu and enables Studio-side mod features when those mods are switched on. Your original executable is backed up as `BuzzQuestionStudio.exe.before-modmanager`. *(If your Studio is a different build, it is left untouched and you can run `BuzzModManager.exe` directly.)*
- **Manages four types of mods:**
  1. **Question Studio mods** (`Studio Cleanup`, `HostVoice + Training`, `Refined Media + Import/Export`): Never modify game files. Switching them on/off updates `addons\addons.json`, and Question Studio refreshes its UI as soon as its window becomes active again.
  2. **Script mods** (`RoundFix`, `8-Player Rounds`, `Multiple Categories + No Repeats`): Wrap specific Lua scripts inside `GLOBALSCRIPTS.PAK` and `Patched\GLOBALSCRIPTS.SDAT.dec` while keeping the original bytecode and saving archive endings in each mod's `original\` folder. Multiple script mods can wrap the same script cleanly, and turning a mod off restores the original files byte-for-byte.
  3. **Recipe mods** (`Character Roster Expansion`): Build mod assets from your own PS3 game copies (extracted JB folder or decrypted `.iso`), then patch them into `game\runtime\` when switched **On** and restore the originals when switched **Off**.
  4. **Game-file mods** (`8P Pie Fight Fix`, new in v0.3.2): Replace whole files of the `game\` folder (only `BuzzQuizWorldRecomp.exe` and `game-build.json`). Each file is checked by SHA-256 before and after: the mod refuses to switch on if your game isn't the exact release it was made for, the originals are backed up in the mod's `original\` folder, and switching **Off** puts them back.

### Question Studio build (updated 2026-12-17)
The Mod Manager now ships a modded Question Studio for **v0.3.29** as well as for v0.3.27 (one per original Studio, in `ModManager-Setup\studio\<SHA-256 of the original>\`). The v0.3.29 build has every Studio mod feature of the v0.3.27 one, rebased onto v0.3.29's Studio (multilingual quizzes, shared media), and passes all of Studio's own and the mods' tests. **Updating from v0.3.27:** BuzzSetup replaces Question Studio with the plain v0.3.29 one; run `Install-ModManager.bat` again to get the modded one back (your mods and their settings are kept).

The Question Studio that comes with the Mod Manager adds:
- **Tools from mods:** a mod whose `mod.json` has a `"studioTool"` section gets its own entry in Studio's `···` menu while it is on. Studio runs the mod's own Python script from the mod's folder (used by **ModPack Builder for RPCS3/PS3**), so no new Studio is needed per tool.
- The Studio parts of **Big Packs** and **PKG Option for Build Pack**.

Run `Install-ModManager.bat` again to update Question Studio (your mods are kept). Each change is a separate patch in `for-developers\studio-patch\mods\` (`*-v0.3.27.patch` and `*-v0.3.29.patch`).

### How to Install

1. Prepare **Buzz! Quiz World** in your `BuzzPrepare` folder using `BuzzSetup` first (so `BuzzQuestionStudio.exe`, `Qt6Widgets.dll`, and `game\runtime\disc\PS3_GAME\PARAM.SFO` exist).
2. If you haven't launched **Buzz! Quiz World** in that folder yet, **start it once and close it** so it unpacks its update script cache (`dev_hdd0\game\BCES00647\USRDIR\Patched\GLOBALSCRIPTS.SDAT.dec`).
3. Copy `Install-ModManager.bat`, `Uninstall-ModManager.bat`, and the `ModManager-Setup\` folder from `Mod Manager\` into your `BuzzPrepare` folder.
4. Run **`Install-ModManager.bat`**.


### How to Uninstall

Run **`Uninstall-ModManager.bat`** from your `BuzzPrepare` folder. It will:
1. Turn off all active mods (`BuzzModManager.exe --turn-off-all`) so all game files return to their untouched originals.
2. Restore the original `BuzzQuestionStudio.exe`.
3. Remove `BuzzModManager.exe` and ask whether you want to keep or delete the `addons\` folder.

---

## 2. Quick Start

1. Copy Mod Manage folder contents inside `BuzzPrepare\`
2. Install the Mod Manager (`Install-ModManager.bat` inside `BuzzPrepare\`).
3. Launch Buzz! Quiz World once and close it (if you haven't already).
4. Copy the desired mod folders into `BuzzPrepare\addons\`.
5. Open `···` → **Mod manager…** in Question Studio.
6. For **Character Roster Expansion**, click **Configure…**, select your 3 source games, and click **Save & Build**.
7. Toggle on the mods you want.
8. If you change rounds or categories using **RoundFix**, **8-Player Rounds**, or **Multiple Categories + No Repeats**, **rebuild and reinstall your quiz pack** before playing.

---

## 3. Included Mods

### Character Roster Expansion (v1.0)
*Type: Recipe Mod · Affects: Question Studio & Game*

Adds the contestants and costumes from **Buzz! Quiz TV** and **Buzz! The Ultimate Music Quiz** into **Buzz! Quiz World**, including their voice packs (`CHRSND*.PAK`), mood animations, and round animations (*Pass the Bomb*, *Pie Fight*, and *Eliminator / Over the Edge*).

#### Requirements
Your own copies (extracted JB folder or decrypted `.iso`) of:
- **Buzz! The Ultimate Music Quiz** — Europe (`BCES00831`)
- **Buzz! Quiz TV** — Europe (`BCES00303`)
- **Buzz! Quiz TV** — USA (`BCUS98145`)
- Prepared **Buzz! Quiz World** (`BCES00647`) in `BuzzPrepare`.

#### How to Use
1. Copy `Character Roster Expansion\` into `BuzzPrepare\addons\`.
2. In Mod Manager, click **Configure…** on **Character Roster Expansion**, select the paths for the 3 games, and click **Save & Build** (creates ~405 MB in `files\` verified by SHA-1).
3. Switch the mod **On**.
4. While On, it patches `GLOBAL.PAK`, `GLOBALSCRIPTS.PAK`, `GLOBALSCRIPTS.SDAT.dec`, and adds `CHRSND02/03/05/08/12/13/18/25/35/46.PAK`. Switch **Off** to restore the originals.

---

### RoundFix (v1.3)
*Type: Script + Studio Mod · Affects: Question Studio & Game*

#### What It Does
Fixes custom pack round selection and adds per-round gameplay options:
- **Question Studio:**
  - Offers all **11 round types** in Round Setup (`Build pack` step 1 with Studio Cleanup, or `··· > Round plans…`): *Point Builder*, *Trigger Finger*, *Fastest Finger First*, *On the Spot*, *Pass the Bomb* (2–4 players; 5–8 players with *8-Player Rounds*), *Pie Fight*, *Eliminator*, *Boiling Point*, *High Stakes*, *Point Stealer*, and *Final Countdown*.
  - Adds per-round toggles for **2 to 4 players** and **5 to 8 players** rounds:
    - **Questions in this round:** `Text`, `Pictures`, `Music`, `Video` (defaults to each round's normal game behavior; at least one type must remain enabled).
    - **Gradual answers:** Types answers in over 10 seconds while players can already answer (like *Pie Fight*).
  - Modified rounds are marked `· custom settings` in the round list.
- **Game:**
  - Custom packs play **your own round list in your exact order** with each round's settings, instead of falling back to the fixed four-round *Point Builder* plan.
  - Allows every round type to be played with **2 or more players**.
  - *v1.3:* **The round settings now really apply in game.** The game runs the menus and the quiz in separate Lua states, so in v1.0–v1.2 the pack's settings never reached the rounds (every round played with the game's defaults). Question Studio now also writes them into the pack's text table, which the quiz can read. Play-tested. **Rebuild your packs** with the new Question Studio (Mod Manager package) after updating.
  - *v1.2:* Text-only rounds (*Pass the Bomb*, *Pie Fight*, *Eliminator*, *On the Spot*, *Boiling Point*, *Final Countdown*) stay text-only unless you allow other kinds.

#### How to Use
1. Copy `RoundFix\` into `BuzzPrepare\addons\` and switch **RoundFix** **On**.
2. Set up your rounds and per-round question/reveal settings in Question Studio, then **build and reinstall your quiz pack**.
3. **Tip:** Question kinds are a *preference*—make sure your pack contains enough questions of each enabled media type for that round.

*(Wraps `menu_callbacks.clu`, `roundthemenames.clu`, and `answerbarsupport.clu` while On.)*

---

### 8-Player Rounds (v0.17)
*Type: Script + Studio Mod · Affects: Question Studio & Game · **Requires RoundFix On***

#### What It Does
Enables **Pass the Bomb**, **Pie Fight**, **Point Stealer**, and **Eliminator** for **5 to 8 player** games. Games with 2 to 4 players are unchanged, except the Pie Fight points.

- **Question Studio:** Adds **Pass the Bomb** to the **5 to 8 players** round list (giving all 11 round types when used with RoundFix).
- **Game (5–8 players only):**
  - **Quiz Pack Game menu:** Choosing a pack asks **2 to 4 players** or **5 to 8 players** (instead of always launching a 2–4 player game).
  - **Point Stealer** *(complete)*: Uses the 8-player question layout, adapts victim selection to riser lights (other players with >0 points light up white one at a time; press the red buzzer when your target's light is on; stealer stands on green and the chosen victim flashes red), awards/deducts 300 points (never below 0), displays localized *Win 300* / *Lose 300* tabs, plays post-steal host commentary, and re-sorts score panels.
  - **Pie Fight:** Throw camera shows the targeted player being hit instead of firing toward the 4-player seats. Points by finishing place, **the same as Over the Edge** (the game's own tables; v0.16, with **2 to 8 players**): 2p 1000/0 · 3p 1000/500/0 · 4p 1000/500/250/0 · 5p 1000/750/500/250/0 · 6p 1000/800/600/400/200/0 · 7p 1000/830/660/490/330/160/0 · 8p 1000/840/720/580/440/300/160/0. Players out on the same pie share the better place.
  - **Eliminator** *(ready)*: Places Buzz in his normal spot, fixes the missing goo-reveal camera, and alternates between 3 wide 8-player fall shots.
  - **Pass the Bomb:** Plays with 8-player seat camera shots, and the bomb holder's animations stay in step with the bomb (fixed in v0.13). **3 bombs**, as in the game (v0.14 had 5; back to 3 in v0.15).
  - **Question screen:** A 5–8 player game started with only **2 to 4 players** keeps the 4-player question tab, as the game does (fixed in v0.17: before, the question and "select round" text were missing).

#### Known Issues (v0.17)
- **Pie Fight points** (Over the Edge scoring, v0.16) are not play-tested yet. When updating from v0.13, switch the mod **Off and On** again (v0.14 wraps two more scripts).
- **Pie Fight:** With 8 players it freezes the game (around the 11th pie) **unless [8P Pie Fight Fix](#8p-pie-fight-fix-v10) is On**. The cause is a buffer size in the game itself, not this mod's scripts.
- **Rounds skipped:** Rounds after the first were sometimes skipped in a test pack, most likely because the pack ran out of questions. Give your pack enough questions (some rounds ask up to 30). Not confirmed yet.

#### How to Use
1. Copy `8-Player Rounds\` into `BuzzPrepare\addons\`.
2. Switch **both** **RoundFix** and **8-Player Rounds** **On** (and **8P Pie Fight Fix** if you play Pie Fight with 5–8 players).
3. Configure your 5–8 player rounds in Question Studio, then **build and reinstall your pack**.

*(Wraps `menubranch_home.clu`, `questiontabsupport.clu`, `quizsupportcode_pointstealer.clu`, `quizsupportcode_passthebomb.clu`, `quizsupportcode_piefight.clu`, `quizsupportcode_host.clu`, `quizsupportcode_cameraangles.clu`, `quizsupportcode_eightplayercameras.clu`, `piefightround.clu`, and `passthebombround.clu` while On.)*

---

### 8P Pie Fight Fix (v1.1)
*Type: Game-file Mod · Affects: Game · **Needs Mod Manager v0.3.2 and Buzz! Quiz World Recomp v0.3.29** (v1.0, in this repository's history, is for v0.3.27)*

#### What It Does
Fixes **Pie Fight freezing with 8 players**. Confirmed: a full 8-player Pie Fight round now plays to the end.

#### The Problem
The game builds its 3D drawing commands with SPU jobs and puts each frame's output into one of 8 buffers of **384 KB**, a size chosen for Pie Fight's normal 4 players. With 8 characters, their pies and the cream on them, the output grows during the round until one frame no longer fits. The graphics chip then runs past the end of that buffer, returns through the next buffer's jump to a point 32 bytes too far, and skips one "this block is finished" signal. The game waits for that signal forever: the freeze. It is a limit of the game's own start-up settings, not a bug in 8-Player Rounds or in the recomp runtime.

#### The Solution
The 8 buffers are doubled to **768 KB** each (6 MB instead of 3 MB): one 4-byte value in `BuzzQuizWorldRecomp.exe` (file offset `0x040EB756` in v0.3.29, `0x040C7126` in v0.3.27; `0x60000` → `0xC0000`). The largest frame seen used 379 KB, so there is about twice the headroom. The full investigation, with the log evidence and the diagnostic code that found it, is in `docs\PROBLEM-AND-SOLUTION.txt` and `docs\ringdiag.patch`.

#### How to Use
1. Copy `8P Pie Fight Fix\` into `BuzzPrepare\addons\` (Mod Manager **v0.3.2** or later is needed).
2. With the game closed, switch it **On**. It replaces `game\BuzzQuizWorldRecomp.exe` and `game\game-build.json` with the patched copies (originals backed up).
3. Switch **Off** to restore the original runtime. If the recomp runtime is updated, the mod refuses to switch on until it is remade for the new version.
4. **Updating the runtime while it is on:** BuzzSetup replaces the patched exe. Switch the mod **Off** (the Mod Manager sees the new exe and leaves it as it is) and, with the version of the mod made for the new runtime, **On** again.

#### RPCS3 / PS3
`mod.json` also describes the change as an EBOOT patch (`lis r0,6` → `lis r0,0xC` at `0x269D20`, the instruction the exe's value comes from). **ModPack Builder for RPCS3/PS3** puts the patched program inside its PKG as `USRDIR/EBOOT.BIN`, so no separate patch file is needed. The game's EBOOT is the same in v0.3.27 and v0.3.29, so this patch didn't change. *Not confirmed on RPCS3 yet.* The patched program has a new PPU hash, so other RPCS3 patches made for the original hash stop applying.

---

### Multiple Categories + No Repeats (v1.0)
*Type: Script + Studio Mod · Affects: Question Studio & Game*

#### What It Does
- **Question Studio:** Adds **"Also in"** under *Subcategory* in the question editor so you can assign a question to multiple categories (built-in or custom). Category counts and filters update automatically, and **Build pack** writes a copy into each extra category sharing the same narration number.
- **Game:** Tracks asked questions across the entire match so a shared question is asked **at most once per game**, even if multiple categories containing it are played. (Silent placeholder clips for un-narrated questions do not count as repeats.)

#### How to Use
1. Copy `Multiple Categories + No Repeats\` into `BuzzPrepare\addons\` and switch it **On**.
2. Tag questions with extra categories using **Also in** in Question Studio, then **rebuild and reinstall your pack**.

*(Wraps `quizsupportcode_rounds.clu` and `quizsupportcode_startend.clu` while On.)*

---

### No Answer = Wrong Answer (v1.0)
*Type: Script Mod · Affects: Game · Optional*

#### What It Does
Changes **Over the Edge** (the game's *Eliminator* round) so that nobody can sit out a question, for 2 to 8 players, however many are left:

| this question | result |
|---|---|
| Someone answers right first | Everyone else loses a life (the game's own rule, unchanged) |
| Someone answers wrong first | Only that player loses a life (the game's own rule, unchanged) |
| Nobody answers at all | **Every player still in loses a life** and plays the wrong-answer sequence (red riser, one step closer to the edge) |
| Nobody answers, a player is on their last life | That player **keeps it and doesn't fall**: the next question plays, so the round always has a winner |

The 1-player Over the Edge Challenge is unchanged. *Not play-tested yet.*

#### How to Use
1. Copy `No Answer = Wrong Answer\` into `BuzzPrepare\addons\` and switch it **On**. Switch it **Off** to play the game's own rules.

*(Wraps `eliminatorround.clu` while On.)*

---

### Studio Cleanup (v1.2)
*Type: Studio Mod · Affects: Question Studio only*

#### What It Does
Streamlines Question Studio's interface without touching any game files:
- **Trims the `···` menu:** Hides *OmniVoice…*, *Assign categories after import…*, *Recover game media*, *Improve media quality…*, and *Questions that need media*. (Automatic recovery during pack build and per-question warnings remain active.)
- **Removes OmniVoice & Generate speech:** Hides the **Generate speech** button under narration and removes OmniVoice from Studio. Narration comes from **Host voice…** (*HostVoice + Training* mod) or **Import…**.
- **Top-level Categories view:** Adds a **Questions / Categories** switcher bar under the header with **Save categories** and **Discard changes** buttons.
- **Two-step Build Pack flow:** Clicking **Build pack** opens Round Setup first (**Step 1 of 2: rounds**), followed by the build window (**Step 2**), and renames the tabs to **2 to 4 players** and **5 to 8 players**.

#### How to Use
Copy `Studio Cleanup\` into `BuzzPrepare\addons\` and switch it **On** in Mod Manager. Return to Question Studio to see the updated workspace.

---

### HostVoice + Training (by HandyLemons) (v1.0)
*Type: Studio Mod · Affects: Question Studio only*

#### What It Does
Integrates **BuzzToolkit by HandyLemons** (Chatterbox voice cloning and training, installed separately) into Question Studio to generate question narration in the Buzz host's own voice:
- **Host voice window** (`··· > Host voice (BuzzToolkit)…`, **Host voice…** under narration, or in Generate speech):
  - **Voice & generate:** Point to your BuzzToolkit folder/Python environment, choose CPU or GPU (NVIDIA CUDA / AMD ROCm, with an option to skip MIOpen kernels on AMD), pick a language voice model and reference clip, enable Whisper pronunciation checking (up to 4 tries) and loudness mastering (-13.5 LUFS, 48 kHz), tweak Chatterbox voice style (`exaggeration`, `cfg_weight`, `temperature`), **Preview voice**, **Generate for question** (audition and choose from 4 saved takes), or **Fill missing narration** across all un-narrated questions.
  - **Pronunciation & word tester:** Edit your language's `pronunciation\<LANG>.txt` list and test words/phrases side-by-side with real game clips.
  - **Voice trainer:** Train a host voice model from your extracted PS3 game disc (`--disc`) and decrypted DLC packs (`--pack`) in Preview (~500 clips), Standard, or Best modes, and view the `VOICE_REPORT`.
- **Per-question pronunciation (`Pronunciation…` under narration):**
  - Add question-specific **word replacements**, set **Read full question as**, and insert **`[pause]`** (0.5 s) or **`[pause 0.1]`** (0.05–5 s) markers so pauses are placed cleanly at natural gaps without breaking sentence melody. (Stored per language as `pronounce` in the project file, with full undo support.)

#### Requirements
- **BuzzToolkit by HandyLemons** with its Python environment (not included).
- **FFmpeg** configured in Question Studio (`··· > Media engine (FFmpeg)`).
- **For voice training:** Your extracted PS3 game disc (the folder containing `PS3_GAME`). A GPU (CUDA or ROCm) is recommended; CPU works slowly.
- *Not included:* "Say it like this" (recording your own voice guide) and player-name generation.

#### How to Use
1. Copy `HostVoice + Training (by HandyLemons)\` into `BuzzPrepare\addons\` and switch it **On**.
2. Open `··· > Host voice (BuzzToolkit)…` in Question Studio and select your BuzzToolkit folder.

---

### Refined Media + Import/Export (v1.0)
*Type: Studio Mod · Affects: Question Studio only*

#### What It Does
Improves narration/music editing and adds batch audio export/import in Question Studio without touching game files:
- **Narration row:** Renames *Add recording* to **Import…** and adds **Export…** (default filename ends with `[<question id>]`).
- **Music row (`MEDIA`):** Always displays the active clip name (or missing/no-music status) and adds **Add music** / **Change music** (`WAV`, `MP3`, `OGG`, `FLAC`, `RSF`, `WEM`), **Export…**, and **`×`** (remove).
- **Batch clip transfer (`··· > Narration and music clips`):**
  - **Export narration clips… / Export music snippets…:** Exports every clip into a folder as `<number> <question start> [<question id>].<ext>` alongside `narration-clips.csv` or `music-clips.csv` (which also flags questions missing clips).
  - **Import narration clips… / Import music snippets…:** Edit or re-record clips in any external audio editor, then import the folder back in one undoable step—files are matched automatically by `[<question id>]` in the filename.
  - Game audio formats (`RSF`/`WEM`, ATRAC `WAV`) are converted to standard **16-bit PCM WAV** on export (requires **FFmpeg** via `··· > Media engine (FFmpeg)`).

#### How to Use
Copy `Refined Media + Import-Export\` into `BuzzPrepare\addons\` and switch it **On** in Mod Manager.

---

### Big Packs (v1.0)
*Type: Studio Mod · Affects: Question Studio only*

#### What It Does
Lets one question pack use up to **499 categories** (main + sub) instead of 99, so the game's **whole question set** (about 306 categories) can be imported and rebuilt as **one custom pack** with your own rounds.

The 99 limit is Question Studio's own choice (each custom pack gets a block of 100 category numbers so several packs fit side by side), not the game's: the game uses category numbers up to 999, its own question set already has ~306 categories in one pack, and 500–999 are free for custom packs.

- Importing game questions keeps every category (before, questions past the 99th category were left without one).
- The Categories window, opening and merging projects, and **Build pack** accept up to 499.

#### How to Use
1. Copy `Big Packs\` into `BuzzPrepare\addons\` and switch it **On**.
2. Import the game's questions (e.g. the disc's `PACK0100\GRCPACK0100.PAK`), set up your rounds, and **Build pack** with **category base 500** (the base plus the number of categories must stay under 1000).
3. Remove other custom packs that use numbers in the same range first, or Studio reports there are no free category numbers.

*A project with more than 99 categories only opens while the mod is on. Test the big pack in the Recomp first: the game has run its own ~306-category pack, but not yet one this size next to it.*

---

### PKG Option for Build Pack (RPCS3/PS3) (v1.0)
*Type: Studio Mod · Affects: Question Studio only*

#### What It Does
Adds **Save PKG (RPCS3/PS3)** to **Build pack**, next to *Save .edat copy* and *Install in game*: the pack is also saved as an installable PKG for **RPCS3** or a modded PS3, in the packs folder (e.g. `GRCPACK0110.pkg`).

- The pack is encrypted as a free-license EDAT with the game's own key (the key its official update uses; Studio finds it in the game's `EBOOT.elf` the first time, in about 2 seconds, and remembers it). **No `.rap` file is needed.**
- Every pack is checked after encryption (hashes, then decrypted again and compared).
- **Import** in Studio can open these PKGs again while the mod is on.

#### How to Use
1. Copy `PKG Option for Build Pack (RPCS3-PS3)\` into `BuzzPrepare\addons\` and switch it **On**.
2. In **Build pack**, tick **Save PKG (RPCS3/PS3)** (the game environment / runtime must be set: the key comes from the game).
3. RPCS3: **File > Install Packages/Raps/Edats**. Building the same pack number again and installing the new PKG replaces the old one.

*Not confirmed on RPCS3 yet.*

---

### ModPack Builder for RPCS3/PS3 (v0.4)
*Type: Studio Tool Mod (Python script) · Affects: Question Studio only · Needs Python 3*

#### What It Does
Packs the game mods you choose into **one installable PKG** for **RPCS3** or a modded PS3 (custom firmware or HEN). Open it from `··· > ModPack Builder for RPCS3/PS3…`, tick the mods, click **Build PKG…** and choose where to save.

- **Script and data mods** (RoundFix, 8-Player Rounds, Multiple Categories + No Repeats, Character Roster Expansion): the mods' files are put into the game update's own archives (`USRDIR\Patched\*.SDAT/*.EDAT`), each decrypted from your copy and encrypted again exactly like the original.
- **Character Roster Expansion:** graphics go into `GLOBAL.EDAT`; the new **voice packs** go inside the PKG too, split by language into the update's language archives. **Confirmed on RPCS3:** the new characters show and speak from the PKG alone.
- **Mods that change the game's program** (8P Pie Fight Fix): the patched program goes inside the PKG as `USRDIR/EBOOT.BIN` (a debug SELF: unencrypted, needs no keys; RPCS3 boots those). Each build checks it by reading it back: identical to the game's program except the patched instruction. *Not confirmed on RPCS3 yet.*
- A README next to the PKG explains how to install it.

#### Requirements
- **Python 3** (standard library only). Studio asks for `python.exe` if it can't find it.
- The game prepared with BuzzSetup **including its official update (v1.02)**, and the mods built and switched on in the Mod Manager.
- In RPCS3 (or on the PS3), the official update must be installed first: the PKG replaces its files. To remove the mods, reinstall the official update.

#### How to Use
1. Copy `ModPack Builder for RPCS3-PS3\` into `BuzzPrepare\addons\` and switch it **On** (with the updated Question Studio from this Mod Manager package).
2. In Question Studio, open `··· > ModPack Builder for RPCS3/PS3…`, choose the mods, and click **Build PKG…**.
3. RPCS3: **File > Install Packages/Raps/Edats** and pick the PKG.

*PS3: a debug SELF only runs on firmware that allows them, and the doubled Pie Fight buffers haven't been checked against a real PS3's memory yet.*

---

## 4. Recommended Loadout & Notes

- **All mods are compatible together.** Script mods stack cleanly on the same Lua files, and turning any mod off automatically unstacks and restores everything cleanly.
- **Built-in Pack Workflow:** If you use **Studio Cleanup** + **RoundFix** + **8-Player Rounds** + **Multiple Categories + No Repeats** + **HostVoice + Training** + **Refined Media**, your Question Studio workflow becomes:
  1. Organize categories in the **Categories** view and write/tag questions (**Also in** for shared categories).
  2. Narrate with **HostVoice + Training** (or batch edit/record via **Refined Media**).
  3. Click **Build pack** → configure your 2–4p and 5–8p rounds, media preferences, and gradual-answer toggles (**Step 1**) → build & install the pack (**Step 2**).
- **Always close Buzz! Quiz World** before switching game-affecting mods On or Off, or before running `Uninstall-ModManager.bat`.
