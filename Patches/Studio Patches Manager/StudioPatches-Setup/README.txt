STUDIO PATCHES MANAGER 1.9 (for Buzz! Quiz World Recomp v0.3.32-1 and v0.3.31)
=============================================================================
Fixes, ideas and extra tools for Buzz! Question Studio, each one switched on or off by itself.
It leaves the game alone, except for patches that say so: Big Packs changes a few bytes of the game's program
  and puts them back when it is turned off; a patch can also bring a small game mod, which is removed again with it. Game mods are .buzzmod files: install those with Studio's own mods window.

INSTALL
  1. Copy Install-StudioPatches.bat, Uninstall-StudioPatches.bat and the StudioPatches-Setup folder into
     your BuzzPrepare folder (the one with BuzzQuestionStudio.exe).
  2. Close Question Studio and run Install-StudioPatches.bat.
  3. Put patch folders in BuzzPrepare\patches\ (for example patches\Enhance All Clips\).
  4. In Question Studio: ... > Studio patches..., and switch on what you want.

WHAT IT CHANGES
  - adds StudioPatchesManager.exe and the patches folder;
  - replaces BuzzQuestionStudio.exe with the same version plus patch support. The original is kept as
    BuzzQuestionStudio.exe.before-studiopatches. It is replaced only if it is exactly the v0.3.32-1 or
    v0.3.31 Windows release; any other version is left alone.
  With every patch off, Studio works as released.

AFTER AN UPDATE of Buzz! Quiz World Recomp the "Studio patches..." entry is gone, because the update brings its
own Studio. You need a Studio Patches Manager made for that version.

UNINSTALL
  Run Uninstall-StudioPatches.bat. It puts the original Studio back and asks before deleting patches\.

Making a patch, and the source code: StudioPatches-Setup\for-developers\docs\PATCHES.md
