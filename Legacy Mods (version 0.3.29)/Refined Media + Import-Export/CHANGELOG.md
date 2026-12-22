# Refined Media + Import/Export: changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311), from my copy of the project (made from
v0.3.19). **Question Studio only**: the game is not changed. Everything below happens only while the mod is
**on**. With it off, Studio is the released v0.3.27.

## 1.0 (2026-12-14)

### Changed: the question's narration ("Question narration" row)

| before | now | why |
|---|---|---|
| **Add recording** | **Import…** (tooltip "Add recording") | Same action. The name pairs with Export and with the folder import below. |
| n/a | **Export…**, shown when the question has a clip | Save the clip to fix it in an audio editor, or to send it to someone. The suggested file name ends with the question id in brackets, so the edited clip can also come back through the folder import. |

### Changed: music (MEDIA)

| before | now | why |
|---|---|---|
| A "Music" label and **Play**, only for questions that use music | Always a line: **Music: \<file\>**, "The question is missing its music clip." or "No music" | You can see at a glance which clip a question uses. |
| No way to set the clip by hand | **Add music** / **Change music** (WAV, MP3, OGG, FLAC, RSF, WEM) | Music works like pictures and video: add, change, play, remove. |
| n/a | **Export…** and **×** (remove) | Same reasons as for narration. |

### Added: `···` > **Narration and music clips**

- **Export narration clips…** / **Export music snippets…**
  - Every question's clip goes into a folder, named `<number> <start of the question> [<question id>].<ext>`.
  - A list goes with it: `narration-clips.csv` or `music-clips.csv` (file, status, id, language, question,
    answers, narration text). It also lists the questions that have no clip yet ("missing"), so you know what to
    record.
- **Import narration clips…** / **Import music snippets…**
  - Each file in a folder is attached to the question whose id is in its `[brackets]`. A file named just by the
    id works too.
  - Files that match no question are counted and skipped, and so are clips that are already in use.
  - The whole import is one undo step.

**Why:** narrating or fixing many questions one by one in Studio is slow. With a folder you can record, trim or
replace any number of clips in your own audio tool and bring them all back at once. It works with any voice
source: your own recordings, TTS or the host voice.

### Details

- Game audio formats (RSF/WEM, and WAVs that hold ATRAC or another codec) are exported as 16-bit PCM WAV, so
  ordinary editors open them. This uses FFmpeg (`···` > Media engine (FFmpeg)). Plain WAV/MP3/OGG/FLAC files are
  copied as they are.
- Import and export use the project's active content language.

### For the developer

- Source (`studio::modOn("refined-media")`):
  - `pack_media.h/.cpp`: `needsEditableConversion`, `editableAudioWave`;
  - `controller.h/.cpp`: `ClipTransfer`, `exportClips`, `importClips`, `clipCandidate`, and `updateCurrent`
    accepts `"music"`;
  - `main_window.h/.cpp`: the narration and music row buttons, the `audioClipsMenu` submenu, `exportClips`,
    `importClips`, `exportCurrentClip`.
- 21 strings in all 15 catalogs. One string had no translation in my copy ("Cannot create folder %1." was
  looked up in the wrong context); here it uses the `ProjectMedia` translation.
- Tests:
  - `controller_test`: `exportsAndImportsClipsByQuestionId` (round trip, unmatched files, unchanged clips, undo
    and redo, CSV list);
  - `ui_test`: `refinedMediaModAddsClipButtonsOnlyWhileOn`.
- The conversion of game-format clips through FFmpeg was not covered by the automatic tests here (no FFmpeg on
  the test machine). Plain WAV clips were.
