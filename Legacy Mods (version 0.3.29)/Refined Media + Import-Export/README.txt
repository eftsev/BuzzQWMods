REFINED MEDIA + IMPORT/EXPORT 1.0
=================================
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3. Question Studio only; the game is not changed.

Install: this mod needs the Question Studio that comes with this Mod Manager package. If the Mod Manager
is already installed, run Install-ModManager.bat from this package again first (it updates Question Studio
and keeps your mods). Then copy this whole folder into BuzzPrepare\addons\ so it becomes
    BuzzPrepare\addons\Refined Media + Import-Export\mod.json
Then open Question Studio > ... > Mod manager... and switch "Refined Media + Import/Export" on.
Nothing to configure. Go back to Question Studio: the change shows as soon as its window is active again.

While it is on (question editor, MEDIA):
  - Narration: "Import..." (was "Add recording") and "Export..." for the question's clip.
  - Music: "Add music" / "Change music", "Export..." and x (remove); the line says which file is used,
    or that the clip is missing.
  - ... > Narration and music clips: export all narration or music clips to a folder (with a CSV list
    of the questions), edit or re-record them in any audio tool, and import the folder back. Files are
    matched by the question id in [brackets] at the end of the name. An import can be undone.
Game formats (RSF/WEM, ATRAC in WAV) are exported as 16-bit PCM WAV; that needs FFmpeg
(... > Media engine (FFmpeg)).
Switch it off to get the released Studio back.

What changed and why: CHANGELOG.md.
