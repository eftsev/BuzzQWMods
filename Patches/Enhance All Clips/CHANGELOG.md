# Enhance All Clips

## 1.5 (2027-01-02)
- Clips we made now go to -18 LUFS instead of -16.5, close to the loudness of the game's untouched host clips
  (about -19). Clips already at the old level are moved without re-encoding, in 2 dB steps, so they end within
  about 1 dB. Run the tool again to update a pack. The game's own clips still go to -12.5 when "Even out loudness"
  is ticked; `--game-target` on the command line changes that.

## 1.4 (2027-01-01)
- "Even out loudness" now covers imported music too. Studio keeps a file's own loudness: the 8 clips measured
  were up to -6 LUFS, the game's own 85 music clips have a median of -12.8. Louder ones are turned down to it,
  .rsf without re-encoding (`<clip>.music.rsf`), mp3/wav and others as `<clip>.music.wav`. Nothing is turned up.
- Evened out .rsf music also gets the game's own header value for the channels (0; the pack builder writes 01 02).

## 1.3 (2026-12-22)
- Moved from Buzz Mod Manager to Studio Patches Manager (Question Studio v0.3.31): `patch.json` in
  `patches/Enhance All Clips/`. The audio processing is unchanged.
- After the run Studio now really stays on the question you were on; before, it jumped to the first one.

## 1.2 (2026-12-21)
- The new clips show up in Studio on the fly: the tool is now a "project" tool (`"project": true`), so the
  Mod Manager's Studio saves the open pack before the run and reloads it after (keeping the selected question).
  The script gets the open pack as `--project`, lists it first and ticked, and names the packs it changed in
  "reload". Studio side: `studio-tools-project-v0.3.29.patch`.

## 1.1 (2026-12-21)
- "Even out loudness" option (first row of the list, on by default). Measured: the game's own clips are about
  -19 LUFS, generated ones about -13.5, and the game's host also sounds farther away at equal loudness.
  - The game's own clips get the "closer" treatment chosen by ear in Studio (less boom, +4 dB presence at 3 kHz,
    firmer compression) at -12.5 LUFS, encoded with buzz_atrac3 into `<clip>.closer.rsf` and relinked.
  - Clips we made go to -16.5 LUFS: new enhanced clips are made at it, older ones are changed losslessly by
    shifting their ATRAC3 scale factors in 2 dB steps (`atrac3_level.py`) into `<clip>.enhanced.lvl.rsf`.
  - Made from the untouched source every time, so re-runs never stack. `--target`, `--game-target`, `--level off`.
- S-sound fix in the chain (after the treble): during S sounds only, -6 dB at 2.3-4.7 kHz and +2 dB at 6-10 kHz.
  Measured on S sounds, the TTS plus the match EQ had about 3.6 dB too much "Sh" range next to the retail host.
- "Enhance again the clips that were already enhanced" option (second row, off): remakes them from their
  generated clips with the newest settings; leveled `.enhanced.lvl.rsf` links go back to the new `.enhanced.rsf`.
  `--redo` on the command line.
- The AI environment now also has PyAV (ffmpeg's ATRAC3 decoder) to measure clips; added automatically.

## 1.0 (2026-12-21)
- First version. Studio tool (··· > Enhance All Clips…) that enhances the generated question clips of the
  ticked recent packs: Resemble Enhance, match EQ toward the retail host, +3 dB shelf at 6 kHz, loudness and
  peak matched, encoded with buzz_atrac3 (VLC) as `<clip>.enhanced.rsf`, and the questions relinked.
- Skips native (.rsf/.wem) and already enhanced clips; keeps the original clips; backs up each pack JSON once.
- Sets up its own AI environment in %LOCALAPPDATA%\BuzzEnhanceClips on first use.
