8P PIE FIGHT FIX 1.1 (2026-12-17)

1.1: remade for runtime v0.3.29 (same one-byte change, new offset). 1.0 was for v0.3.27.

Fixes 8-player Pie Fight freezing (it froze in every 8-player play test, usually around the
11th pie). Confirmed: with this mod on, a full 8-player Pie Fight round was played to the end
for the first time (play test 16 Dec 2026, 18:38-18:59, no freeze).

Needs:  Buzz Mod Manager 0.3.2 or later (it uses "gameFiles": whole game files are swapped)
        Runtime v0.3.29 (rev e992c9c), the exe with sha256 f2af387d...4d973ce
Goes with: 8-Player Rounds (any version with Pie Fight for 8 players). Harmless without it.

INSTALL / UNINSTALL
  Mod Manager: switch "8P Pie Fight Fix" on with the game closed. Switching it off puts the
  original runtime back (the originals are kept in this folder's "original" subfolder).
  Not together with another mod that replaces the runtime (e.g. "Diagnostic Runtime - Ring
  Trace"): the Mod Manager refuses the second one.
  If the runtime is updated, the Mod Manager refuses this mod (the original doesn't match);
  the fix then has to be made again for the new exe (see "The change" below).

THE PROBLEM (short)
  The game builds its 3D drawing commands with SPU jobs and puts each frame's job output in
  one of 8 buffers of 384 KB. That size was chosen for Pie Fight's normal 4 players at most.
  With 8 characters, their pies and the cream on them, the output grows during a round until
  one frame doesn't fit. The overflowing buffer loses its own "return" jump; the graphics chip
  runs on into the next buffer and returns through that one's jump, to a point 32 bytes too
  far. That skips one "this block is finished" signal. The game waits for that signal before
  it reuses the block, so it waits forever: the freeze.
  Not caused by 8-Player Rounds' scripts, and not a bug in the runtime: it is a size limit
  in the game's own start-up settings that 8 players go past.

THE SOLUTION (short)
  The 8 buffers are made twice as large: 768 KB each (6 MB instead of 3 MB). One 4-byte value
  in the runtime exe. The worst frame seen used 379 KB, so there is about double headroom.

THE CHANGE
  exe file offset 0x040EB756 (v0.3.29; it was 0x040C7126 in v0.3.27):
    before  48 C7 06 00 00 06 00   mov qword [rsi], 0x60000   (384 KB)
    after   48 C7 06 00 00 0C 00   mov qword [rsi], 0xC0000   (768 KB)
  It is the compiled form of the game's EBOOT instruction at 0x269D20 ("lis r0,6"), which
  stores the SpuManaged PushBuffer size at config+0x14 in the config defaults function 0x269D10.
  exe sha256 before: f2af387d86a1a043480462e5bfce25ecfaf493fc8577fb07d96a3daa84d973ce
  exe sha256 after:  8c283ad491afb6688325a4fac33b5bfbad46c157c2aba3b4aedd6731ca3edd1a
  (v0.3.27: e0252cf0...bafe4af -> e26fd8e1...77136e6)
  game-build.json: the installed record with exe_sha256 set to the new hash (the launcher
  checks it). Nothing else in it changes.

  To make it again for another runtime build: find the same 7 bytes (48 C7 06 00 00 06 00)
  shortly after "BA 00 80 00 00 48 0B 56 48 48 89 56 48" (the Edge ring setup in the same
  function), change 06 to 0C, and put the new exe hash in game-build.json.

FILES
  BuzzQuizWorldRecomp.exe          the patched runtime
  game-build.json                  the matching install record
  mod.json                         for the Mod Manager (gameFiles, original and patched hashes)
  docs\PROBLEM-AND-SOLUTION.txt    the full investigation with the evidence, for the runtime's
                                   developer
  docs\ringdiag.patch              the diagnostic code that found it (source diff of
                                   cellGcmSys.c, rsx_commands.c and port\main.cpp, v0.3.27)

RPCS3 / PS3
  mod.json's "ps3" section describes the same change as an EBOOT patch (be32 at 0x269D20:
  3C000006 -> 3C00000C, "lis r0,6" -> "lis r0,0xC"). Question Studio's "ModPack Builder for
  RPCS3/PS3" (0.4 or later) patches the game's EBOOT with it and puts it inside the mod-pack PKG
  as USRDIR/EBOOT.BIN (a debug SELF), so installing the PKG is all RPCS3 needs. The patched
  program has a new PPU hash, so other RPCS3 patches made for the original hash stop applying.
  Not confirmed on RPCS3 yet. A real PS3 only runs debug SELFs on firmware that allows them, and
  has much less memory than the Recomp: check that the game still starts and draws correctly.
