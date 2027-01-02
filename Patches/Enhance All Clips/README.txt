ENHANCE ALL CLIPS 1.5 (2027-01-02)
==================================
A patch for Question Studio; the game is not changed. Needs Studio Patches Manager (Question Studio v0.3.31)
and Python 3 (Studio finds an installed one, or asks for its python.exe).

INSTALL
  Put this folder in BuzzPrepare\patches\, then in Studio: ··· > Studio patches… > switch it on.

WHY
  Generated (TTS) question clips sound duller and hissier in-game than the retail host:
  - the TTS makes nothing above ~12 kHz (it renders at 24 kHz), and has too much 4-10 kHz "fizz";
  - the pack builder's own ATRAC3 encoder spreads its noise evenly over all frequencies, which buries
    the 8-16 kHz detail. Studio previews .wav clips without that encoder, so it only shows in-game.

WHAT IT DOES (per generated clip)
  1. Resemble Enhance (AI speech enhancer, MIT) rebuilds the treble the TTS can't make.
  2. Match EQ toward the retail host's average tone (cuts the fizz, slight lift at 0.8-3 kHz).
  3. +3 dB of treble from 6 kHz.
  3b. S-sound fix: the TTS makes S sound a bit like "Sh" (too much hiss at 2.5-4.5 kHz, where "Sh"
     lives). During S sounds only, 2.3-4.7 kHz goes down 6 dB and 6-10 kHz up 2 dB; vowels untouched.
  4. Same loudness as the original clip, or the middle level when "Even out loudness" is ticked;
     peaks limited to the retail ceiling (-1.9 dBFS).
  5. Encoded with HandyLemons' VLC ATRAC3 encoder (buzz_atrac3.py from BuzzToolkit, MIT) and saved as
     <clip>.enhanced.rsf next to the original. Studio copies .rsf speech into the pack unchanged, so
     the game plays exactly this encode; Studio's preview now plays it like the game does too.
  Then each question (every language) is pointed at its .enhanced.rsf.
  Skipped: native clips (.rsf from the game, .wem from KiP) and clips already enhanced.
  Kept: the original clip files (nothing is deleted). Each pack's JSON is backed up once as
  <pack>.buzz.json.before-enhance.bak.

EVEN OUT LOUDNESS (the first row of the list, ticked by default)
  The game's own host clips decode at about -19 LUFS, generated clips at about -13.5 LUFS. And even at
  the same measured loudness the game's host sounds quieter and far away: it is a relaxed, roomy
  recording, the generated voice is bright and dry. Ticked:
  - The game's own clips get the "closer" treatment, picked by ear in Studio: less boom (-3 dB under
    220 Hz), more presence (+4 dB around 3 kHz), firmer compression (holds word endings up), then
    brought up to -12.5 LUFS and encoded with the VLC encoder into <clip>.closer.rsf (one re-encode,
    about 3 seconds per clip). An existing .closer.rsf is reused; delete it to remake it.
  - Clips we made go to -18 LUFS: new enhanced clips are made at it; clips enhanced before are changed
    WITHOUT re-encoding (ATRAC3 scale factors moved in 2.0 dB steps, atrac3_level.py) into
    <clip>.enhanced.lvl.rsf, within about 1 dB.
  - Imported music keeps its own loudness in Studio, up to 7 dB over the game's music. Clips louder than
    the game's own (-12.8 LUFS) are turned down to it: .rsf WITHOUT re-encoding into <clip>.music.rsf,
    mp3/wav and others into <clip>.music.wav. Quiet clips and the game's own music stay as they are.
    Build the pack again afterwards.
  Results are always made from the untouched source clip, so running again never stacks changes.
  Unticked, loudness is left as it is. .wem clips (KiP) are not changed.
  Other levels: python enhance_all_clips.py --run --pack "<pack>.buzz.json" --target -18 --game-target -12.5
  (--level off enhances only).

USE
  1. Open your pack in Question Studio.
  2. ··· > Enhance All Clips…  Your recent packs are listed with how many clips each has to enhance;
     the pack open in Studio comes first and starts ticked. Leave "Even out loudness" ticked (or untick it).
  3. Enhance clips. Studio saves the open pack first. Evening out alone takes well under a second per clip;
     enhancing about 15 seconds per clip on the CPU (100 clips ~ 25 minutes). The window can't be
     closed while it works. If it stops, run it again: finished clips are kept and skipped.
  4. When it is done, Studio reloads the open pack by itself, so the questions already play the new clips
     (the question you were on stays selected). Other ticked packs: reopen them (File > Open recent)
     before you edit them.
  New clips you generate later are .wav again: run the tool again to enhance just those.
  "Enhance again the clips that were already enhanced" (second row, off by default) remakes the
  enhanced clips of the ticked packs from their generated clips, to give them the newest settings
  (for example the S-sound fix of 1.1). Needs the generated clip still next to the enhanced one.

FIRST RUN
  Creates %LOCALAPPDATA%\BuzzEnhanceClips (about 2.5 GB): a Python environment with PyTorch (CPU),
  Resemble Enhance and its model from Hugging Face (ResembleAI/resemble-enhance). Needs internet and
  Python 3.9-3.12 on the PC (PyTorch has no builds for newer Python yet; the py launcher is used to
  find one). It also gets PyAV (ffmpeg's ATRAC3 decoder, to measure clips); an environment made by
  1.0 gets it added on the next run. Log: %LOCALAPPDATA%\BuzzEnhanceClips\setup.log. Delete that folder to remove it.
  resemble-enhance imports DeepSpeed only for training; a small stub stands in for it.

FILES
  enhance_all_clips.py   the Studio tool (standard library only)
  enhance_worker.py      the audio chain, runs in the AI environment
  atrac3_level.py        lossless volume change of ATRAC3 clips (scale-factor shift)
  eq_match_fir.npy       the match EQ (2047-tap linear-phase filter, measured on retail vs generated clips)
  buzz_atrac3.py         ATRAC3 encoder from BuzzToolkit 0.1.6 by HandyLemons (MIT, LICENSE-BuzzToolkit.txt)

Without Studio:
    python enhance_all_clips.py --list
    python enhance_all_clips.py --run --items <id>,<id>     (ids from --list)
    python enhance_all_clips.py --run --pack "<pack>.buzz.json"
