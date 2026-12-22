MODPACK BUILDER FOR RPCS3/PS3 0.4 (2026-12-16)
==============================================
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3. Question Studio only; the Recomp is not changed.

The tool is the Python script modpack_builder.py in this folder (standard library only; AES comes from
Windows). Question Studio runs it from its ··· menu through "tools from mods" (mod.json "studioTool"),
which needs the Question Studio of this Mod Manager package once. Needs Python 3 on the PC: Studio finds
it (py launcher, PATH, or the one HostVoice uses) or asks for python.exe.
It can also run without Studio:
    python modpack_builder.py --list --root <BuzzPrepare folder>
    python modpack_builder.py --run --root <BuzzPrepare folder> --output <file.pkg> --items id,id

Install: copy this whole folder into BuzzPrepare\addons\, then in Question Studio > ··· > Mod manager...
switch "ModPack Builder for RPCS3/PS3" on.

USE
  Question Studio > ··· > ModPack Builder for RPCS3/PS3...
  1. Tick the mods you want in the pack. Only mods that change the game are listed (Studio-only mods
     aren't); the ones that are on in the Mod Manager start ticked.
  2. Build PKG... asks where to save the PKG, then builds it (about 20 seconds with all mods; the first
     time it also finds the update's key in the game's EBOOT and remembers it in
     %LOCALAPPDATA%\BuzzModPackBuilder\cache.json, not in this folder).
  Next to the PKG it writes:
    <name> - README.txt         how to install everything
    <name> - disc files\        only if a mod adds disc files that can't be put in the PKG (none of the
                                current mods: the roster's voice packs go inside the PKG)

  Needs: the game prepared with BuzzSetup including its update (v1.02), and the mods built/turned on
  once in the Mod Manager (the pack takes their built files from addons\<mod>\files).
  On RPCS3 / PS3: the official v1.02 update must be installed before the PKG.

WHAT IT DOES
  The game's update keeps its files in dev_hdd0/game/BCES00647/USRDIR/Patched as encrypted archives
  (*.SDAT, *.EDAT) that override the disc's archives file by file. For each archive a mod touches:
    - your own original is decrypted (the EDATs' key is found in the game's EBOOT),
    - the mods' files are added, the same way the Mod Manager adds them,
    - it is encrypted again exactly like the original (tested: re-encrypting an unchanged archive gives
      the original bytes back).
  All of them go in one debug-type PKG (content ID EP9000-BCES00647_00-BUZZMODPACK00001) that installs
  over the update. Debug PKGs need no signature; RPCS3, custom firmware and HEN install them.
  Disc archives that the update overrides (GLOBALSCRIPTS, the language archives, GLOBAL) are put in
  their update archive instead. New voice packs (CHRSNDnn.PAK) are split by language into the update's
  language archives (GRC/... into GRC.EDAT): the game finds files by path in every archive it mounts.
  Languages this edition doesn't have are left out.

LIMITS (0.1)
  - Tested by decrypting the PKG again and comparing every archive with what the Recomp plays (identical).
    Not yet tested on RPCS3 or a PS3.
  - Character Roster Expansion: confirmed on RPCS3 (2026-12-16) with only the PKG: the new characters
    show (graphics from GLOBAL.EDAT) and speak their voice lines (voices from the language EDATs).
  - Pie Fight Fix (and any mod with mod.json "ps3" patches): the game's program is patched and put in the PKG
    as USRDIR/EBOOT.BIN, a debug SELF (not encrypted; no keys). RPCS3 boots those. Checked by decoding it with
    BuzzSetup's own reader: identical to the game's program except the patched instruction. A PS3 only runs
    debug SELFs on firmware that allows them; not tested. To undo, reinstall the official update.
  - The PKG has no PARAM.SFO, so it doesn't change the installed update's version or title.
  - Strings are English only.

