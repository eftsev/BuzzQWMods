HOSTVOICE + TRAINING (BY HANDYLEMONS) 1.0
=========================================
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3. Question Studio only; the game is not changed.

Needs:
  - BuzzToolkit by HandyLemons, with its Python environment (not included). Studio asks for its folder.
  - For training: your extracted PS3 game disc (the folder containing PS3_GAME). A GPU is recommended
    (NVIDIA CUDA or AMD ROCm); the CPU works but is slow.
  - FFmpeg (Question Studio: ... > Media engine (FFmpeg)).

Install: this mod needs the Question Studio that comes with this Mod Manager package. If the Mod Manager
is already installed, run Install-ModManager.bat from this package again first (it updates Question Studio
and keeps your mods). Then copy this whole folder into BuzzPrepare\addons\ so it becomes
    BuzzPrepare\addons\HostVoice + Training (by HandyLemons)\mod.json
Then open Question Studio > ... > Mod manager... and switch "HostVoice + Training" on.
Nothing to configure here. Go back to Question Studio: the change shows as soon as its window is active again.

While it is on:
  - ... > Host voice (BuzzToolkit)...   the host voice window (also: "Host voice..." under the question's
    narration, and a button in the Generate speech window):
      Voice & generate               BuzzToolkit folder, GPU, voice model, voice style; Preview voice,
                                     Generate for question (then Choose host take of 4), or
                                     Fill missing narration for every question without one.
      Pronunciation & word tester    the language's pronunciation list, and a word/phrase tester.
      Voice trainer                  train the host voice of a language from your disc (and DLC packs).
  - "Pronunciation..." under the narration: how this question is read (word replacements, "Read full question
    as", and Insert pause for [pause] markers).
Switch it off to get the released Studio back. Projects keep the pronunciation you set.

Not included: "Say it like this" (recording your own reading as a guide), and anything about player names.

What changed and why: CHANGELOG.md.
