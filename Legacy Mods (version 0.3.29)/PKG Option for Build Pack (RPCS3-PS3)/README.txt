PKG OPTION FOR BUILD PACK (RPCS3/PS3) 1.0
=========================================

A Question Studio mod. While it's on, Build pack has a third destination next to "Save .edat copy" and
"Install in game":

    [x] Save PKG (RPCS3/PS3)

The PKG is saved in the packs folder ("Saved packs folder"), next to the .edat copy, named after the pack
(e.g. GRCPACK0110.pkg). It can be ticked alone, or with the other two. The result window shows where it is.

Install it in RPCS3 with File > Install Packages/Raps/Edats. Building the same pack number again and
installing the new PKG replaces the old one, so the test loop is: edit > Build pack > install the PKG.

How
  The Recomp reads packs as plain archives; RPCS3 and a PS3 open them through the game's DRM check. So the
  pack is encrypted as a free-license EDAT with the game's own key (the one its official update uses, which
  Studio finds in the game's EBOOT.elf the first time, in about 2 seconds, and then remembers) and put in a
  debug-type PKG that installs to dev_hdd0/game/BCES00647/USRDIR/PACKnnnn/. No .rap file is needed.
  Every pack is checked after encryption (hashes, then decrypted again and compared).
  Needs the game environment (runtime) with the game's update, so that row is used too.

Importing such a PKG in Studio
  While this mod is on, Import also opens these PKGs (Studio tries the game key it remembered).

Notes
  - Replaces the "Question Pack PKG Exporter" mod (a separate Python window); that one is removed.
  - Studio patch: studio-pack-pkg-v0.3.27.patch (installed with the Mod Manager). Code: src/ps3_pkg_export.*
  - Tested: Studio's builder test buildsAPkgForRpcs3; a real pack's PKG checked with a separate decoder
    (identical to the .edat). RPCS3: to be confirmed.
