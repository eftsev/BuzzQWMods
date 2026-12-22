# HostVoice + Training (by HandyLemons): changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311), from my copy of the project (made from v0.3.19).
**Question Studio only**: the game is not changed. Everything below happens only while the mod is **on**. With it
off, Studio is the released v0.3.27.

The voice itself comes from **BuzzToolkit by HandyLemons**: Chatterbox voice cloning, host voice models and voice
training. BuzzToolkit is not included and is installed separately. This mod is the Question Studio side: it runs
BuzzToolkit through a small Python bridge that is built into Studio (`resources/host_voice_bridge.py`).

## 1.0 (2026-12-14)

### Added: the host voice window

It opens from `···` > **Host voice (BuzzToolkit)…**, from **Host voice…** under the question's narration, and from
**Host voice (BuzzToolkit)…** in the Generate speech window. It has three tabs.

**Voice & generate**
- **BuzzToolkit environment and hardware:**
  - the BuzzToolkit folder and its Python, found automatically when possible;
  - the device: automatic, GPU (CUDA / AMD ROCm) or CPU;
  - a GPU check, and the AMD ROCm setup;
  - "skip MIOpen kernels" for AMD cards.
- **Voice model** and reference clip of the language, or your own WAV.
- **Audio quality:**
  - check the pronunciation with Whisper (up to 4 tries);
  - master to the game's level (-13.5 LUFS, 48 kHz).
- **Voice style**, Chatterbox's own settings, saved per language:
  - Expressiveness (`exaggeration`);
  - Pace and diction (`cfg_weight`);
  - Variation (`temperature`).
- **Preview voice**, **Generate for question**, and **Fill missing narration (n)** for every question that has no
  narration yet. Results are attached as one undoable change.
- **Choose host take:** after **Generate for question**, all 4 takes are kept. You can listen to each one and pick
  it with **Use this take** (undoable). The take Studio puts in use first is the one the automatic check liked
  best.

**Pronunciation & word tester**
- The language's pronunciation list in BuzzToolkit (`pronunciation/<LANG>.txt`): word replacements, letters, and
  numbers read as words or as digits. You can edit it, check it and save it.
- A word or phrase tester (`voice_trainer.say`): hear a few takes of any word, next to real clips from the game.

**Voice trainer**
- Trains a language's host voice with BuzzToolkit's `voice_trainer`:
  - inputs: your extracted PS3 disc (`--disc`) and decrypted DLC packs (`--pack`);
  - work folder and model name;
  - modes: Preview (~500 clips plus an estimated time), Standard and Best;
  - `--retext` after the pronunciation list changes, and `--retrain-s3gen` / `--retrain-t3`.
- The training log shows in the window. **Voice report (VOICE_REPORT)…** shows how the model handles the pack's
  lines.

### Added: the question's own pronunciation

Under the narration there is a new line: a summary (for example "Default question pronunciation") with
**Pronunciation…** and **Host voice…**. **Pronunciation…** sets, for that question and language:
- **word replacements**: pick a word of the question and write how to say it;
- **Read full question as**: the whole text the host should read instead of the question;
- **Insert pause**: puts `[pause]` (0.5 s) or `[pause 0.1]` (0.05 to 5 s) at the cursor;
- a live check of what the model will read, and a preview in the host voice.

It is saved in the project as `pronounce` (word → spoken form) next to the existing `tts_text`, per language, and
it can be undone. A question with nothing set saves exactly as before.

**Why:** names, foreign words and numbers were often read wrongly, and the fix belongs to the question, not to the
whole language.

### Pauses in the host voice

The host voice reads the whole line in one go, so the sentence keeps one natural melody. Each `[pause]` is then made
exactly as long as asked, at the quiet gap that matches its place in the sentence.
- A pause is never placed between the syllables of a word. When there is no real gap, it is left out with a warning
  instead.
- While the mod is on, the other engines (Windows/eSpeak voices and OmniVoice) read a marker as a comma, so the
  same text works for every engine.
- With the mod off, Studio passes the text to those engines unchanged, as released.

### Not included, on purpose

- **"Say it like this"**: recording your own reading as a guide for the host. I tried it and the results were not
  good enough, so it is left out: no recording box, no `convert` command in the bridge, and no strings for it.
- **Player names**: anything that generates or edits player names. That will be a separate mod.

### For the developer

- Source (`studio::modOn("host-voice")`):
  - New files, from my copy:
    - `host_voice.h/.cpp`: BuzzToolkit discovery, profiles, voice list, pronunciation, generation with takes, word
      tester, report, training, GPU check and AMD setup;
    - `host_voice_dialog.h/.cpp`;
    - `pronounce_dialog.h/.cpp`;
    - `resources/host_voice_bridge.py`.
  - Changed files:
    - `document.h/.cpp`: `Question::pronounce`; loading accepts `say` as an old name for `tts_text`;
    - `controller.h/.cpp`: `startHostVoice`, `useHostVoiceTake`, `updateQuestionPronunciation`,
      `hostVoiceProjectLines`, `hostVoiceQuestion`, `cancelHostVoice`, the signals for them, and the
      `"pronounce"` patch;
    - `tts.h/.cpp` and `omnivoice.cpp`: `withoutPauseMarkers` / `narrationForOtherEngines`;
    - `main_window.h/.cpp`: the `···` entry, the voice tools row, the Generate speech button, `openHostVoice`,
      `openQuestionPronounce`;
    - `studio.qss`: tab and table styles, only for the two host voice windows.
- 195 strings in all 15 catalogs, in a new `HostVoice` context, translated in my copy.
- Tests, from my copy, plus one new one:
  - `document_test`: `preservesPerQuestionPronunciationAndLegacySayAliases`;
  - `controller_test`:
    - `updatesQuestionPronunciationAcrossLanguagesWithUndoAndProjectLines`;
    - `hostVoiceHelpersAndBridgeWorkWithToolkitAndSupportUndo`: runs the real bridge against a stand-in toolkit;
  - `ui_test`:
    - `editsQuestionPronunciationDialogAndUpdatesSummary`;
    - `opensHostVoiceDialogAcrossTabsWithMockToolkit`;
    - `hostVoiceModShowsItsToolsOnlyWhileOn` (new).
- Not covered by the automatic tests here: generating with a real BuzzToolkit and GPU, and a training run.
