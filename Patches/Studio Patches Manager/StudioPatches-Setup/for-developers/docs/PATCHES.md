# Making a Studio patch

A patch is a folder in `BuzzPrepare\patches\` with a `patch.json`. Studio Patches Manager lists it and
switches it on and off; what is on is kept in `patches\patches.json`. Nothing in the game changes: game
mods are `.buzzmod` files and use Studio's own mods window.

```json
{
  "format": 1,
  "id": "my-patch",
  "name": "My Patch",
  "version": "1.0",
  "description": "One or two sentences, shown in the manager.",
  "studioTool": {
    "menu": "My Tool…",
    "script": "my_tool.py",
    "title": "My Tool",
    "intro": "Text at the top of the window.",
    "list": true,
    "button": "Run",
    "project": true
  }
}
```

## Script patches (`studioTool`)

While the patch is on, Studio's `···` menu has the entry. It opens a window and runs the patch's Python 3
script (`python -I -X utf8 <script> …`). No new Studio build is needed. All keys and the protocol (JSON lines
on stdout) are described at the top of `studio-patch/studio_patches.h`.

With `"project": true` Studio saves the open pack before the run, passes it as `--project <file>`, and reads
it again afterwards if the script's last line names it in `"reload"`.

## Patches in Studio's own code

Add the change to the Studio source behind `studio::patches::on("my-patch")`, ship the rebuilt Studio in
`StudioPatches-Setup\studio\<SHA-256 of the original Studio>\`, and add a folder with a `patch.json` without
`studioTool`. With the patch off, Studio behaves as released.

## Building

1. Check out buzz-quizworld-recomp at the matching release (now v0.3.32-1, 63a8ce6), with `third_party/zlib`.
2. `python studio-patch/apply.py <repo>/studio`
3. `powershell -ExecutionPolicy Bypass -File build.ps1 -Studio <repo>\studio` (Qt 6.8.3, Visual Studio 2022).
   The Studio tests need `ffmpeg` on the PATH.
4. `python package.py <the release's original BuzzQuestionStudio.exe>`

## Mods with a Configure button (.buzzmod)

The patched Studio shows **Configure...** beside an installed `.buzzmod` whose `manifest.json` has a `configure` object:
the player chooses their own games' folders (or decrypted .iso files) and the mod's own script builds its files from
them, so the mod itself carries no game data. The format, and what the script gets and prints, is described at the top
of `studio-patch/mod_setup.h`. On/off and Uninstall in Studio's Mods window put the built files in the game or take
them out. A mod switched in the game's own menu follows the next time the Mods window is opened. Windows only.
