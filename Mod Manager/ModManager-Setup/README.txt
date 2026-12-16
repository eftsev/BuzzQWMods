ModManager-Setup: the files Install-ModManager.bat installs.

  BuzzModManager.exe   the Mod Manager (uses the Qt DLLs already in the BuzzPrepare folder)
  studio\<sha256>\     Question Studio with the "Mod manager..." menu entry. The installer uses it only
                       when the BuzzPrepare folder's own BuzzQuestionStudio.exe has that SHA-256
                       (= Studio v0.3.27 or v0.3.29), so a different Studio version is never replaced.
  for-developers\      design notes, integration notes, the Mod Manager's source, the Studio patch and
                       the tool that makes recipe mods

Keep this folder next to Install-ModManager.bat; it isn't needed by the game.
