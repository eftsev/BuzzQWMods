# ModPack Builder for RPCS3/PS3

## 0.4 (2026-12-16)
- Mods that change the game's program (8P Pie Fight Fix) now go inside the PKG: the builder patches the
  game's EBOOT and adds it as USRDIR/EBOOT.BIN, a debug SELF (unencrypted, needs no keys; RPCS3 reads its
  segments directly). Replaces the separate "RPCS3 patch.yml". Each build checks it by reading it back with
  BuzzSetup's own SELF reader: identical to the game's program except the patched instruction.

## 0.3 (2026-12-16)
- RPCS3 confirmed: the PKG installs and works, including the roster's characters from GLOBAL.EDAT.
- New voice packs (CHRSNDnn.PAK) now go inside the PKG: each voice file goes into its language's update
  archive (GRC/... into GRC.EDAT and so on). The game opens every voice pack at start and finds files by
  path in all mounted archives, the update's EDATs included. Languages this edition doesn't have
  (DEU, ESP, FRA, GBR, ITA, NLD, PRT) are left out. One PKG, no "disc files" folder (it remains only as a
  fallback for files that can't be redirected).
- Confirmed on RPCS3: with the voice packs removed from the disc folder, the new characters speak their
  voice lines from the PKG alone.

## 0.2 (2026-12-16)
- The builder is now this folder's Python script (modpack_builder.py), run by Studio's general
  "tools from mods" hook (mod.json "studioTool"), instead of code compiled into Studio. Same output
  (checked: identical archives, voice packs and patch file), about 20 s for all mods.

## 0.1 (2026-12-16)
- New Studio mod: ··· > ModPack Builder for RPCS3/PS3 builds one PKG from the chosen game mods.
- SDAT/EDAT re-encryption (byte-identical round trip on all 12 update archives), debug PKG writer,
  disc-only archives to a "disc files" folder, EBOOT patches (mod.json "ps3") to an RPCS3 patch file.
- 8P Pie Fight Fix: mod.json gained a "ps3" section (be32 0x269D20: 3C000006 -> 3C00000C).
- Studio test `studio_modpack_test` (set BUZZ_MODPACK_ROOT to also check a prepared game).
