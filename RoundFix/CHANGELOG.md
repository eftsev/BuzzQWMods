# RoundFix: changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311), from my copy of the project (made from v0.3.19).
It has a **Question Studio** part and a **game** part. Everything below happens only while the mod is **on**. With
it off, Studio and the game's scripts are as released, byte for byte.

## 1.3 (2026-12-20)

### Fixed: the round settings never reached the rounds

- **Found in the game log** (`buzz-game.log`, 1.2's diagnostics): every round said `launch=nil`, `globals=` (none)
  and `flags=nil`, so every round played with the game's own settings (question kinds and gradual answers), in 2-4
  and 5-8 player games. 1.0 to 1.2 all had this problem.
- **Cause:** the game runs each scene (menus, then the quiz) in a new Lua state. Only the menus include the pack's
  scripts, which set the `BuzzRoundFix_<game>` globals, and only the menus see the launch. In the quiz state neither
  exists. (Lua 5.1 stand-in tests ran everything in one state, so they passed.)
- **Fix, Studio:** the pack builder also writes each game's settings as a **named text** with the same key,
  `BuzzRoundFix_p<N>PackGame4p/8p` = `Type=flags,...`. The game's text table is engine-side, so every scene can
  read it (the quiz shows the pack's category names from the same table).
- **Fix, game:** in the quiz state RoundFix finds the pack from the round's question files
  (`GetCurrentRoundPackageInfo`, then `GetNextRoundPackageInfo`; the builder names them `p<N>_...`), picks 4p or 8p
  with `AmDoing8PlayerGame`, and reads the settings with `Text.GetTextFromNamedString`. Last resort: the named
  settings of packs 101-999 whose round at this position is the one being played (only one may match).
  The launch and the globals are still used first where they exist (menus).
- **Packs must be built again** with this Studio: a pack built before has no named settings and keeps playing with
  the game's own settings.
- Diagnostics (`M.debug`) are off again; set it to true for log lines such as `pack file=... game=... named=...`.
- Tested with Lua 5.1 stand-ins of the quiz state (no launch, no globals): every flag combination, 2-4 and 5-8,
  round files known or not, packs built before 1.3, a missing text key. Studio builder test reads the named texts
  back from a built pack. **Play-tested 2026-12-20**: every round of an 8-player game read its pack settings
  (`pack file=p112_... game=p112PackGame8p`, `flags=15`, `flags=31`, ...), and the user confirmed the rounds followed them.

## 1.2 (2026-12-19)

### Fixed: text-only rounds asked pictures, music and video

- **Problem:** Pass the Bomb, Pie Fight, Eliminator, On the Spot, Boiling Point and Final Countdown kept to text questions
  only through `AddRoundType`'s text-only flag (argument 17). Their own question plans (`RoundPlanNonAsset`,
  `RoundPlanFinalCountdown`) are a plain `QUORDER_QUESTIONFILEITERATE`, which takes any question. 1.1 cleared the flag
  for every pack but only swapped in its own plan when a round's kinds differed from the defaults. So a text-only
  round left at its defaults (or in a pack without `Generated/RoundFix`) asked any kind of question.
- **Fix:** these six rounds now always get the stored plan: the kinds the pack allows, or text only, as in the game.
  Other rounds are unchanged.

### Changed

- The pack game is remembered until a launch names another game. A `SetGameLaunch` call without a game name no
  longer forgets it, which would have dropped the round settings (question kinds and gradual answers) for the rest
  of the match.
- **The pack game is also found without the launch.** In play, every round's settings were ignored, gradual answers
  too, in 2-4 and 5-8 player games. The likely cause: the quiz runs with other Lua globals than the menus, so the
  game remembered from `SetGameLaunch` is gone when the rounds ask for it. Now, when it is unknown, the settings come
  from the `BuzzRoundFix_p<N>PackGame4p/8p` global for the player count whose round at the current position
  (`GetCurrentRoundInGame`) is the round being played; with several, the one as long as the game
  (`GetNumberOfRoundsInCurrentGame`).
- **Diagnostics** (`M.debug`, on for now): one line per round and per decision (install, launch, which game, flags,
  plan swap, answer reveal), sent to the game's own debug outputs: `LogStringToFile` (`BuzzRoundFix_<state>.txt`),
  `PrintDebugMessage` and `print`, each in `pcall`.
- Tested with Lua 5.1 stand-ins: plans per round with and without a pack, launches, the gradual answers on, off
  and untouched, and a fresh state with no launch (2-4 and 5-8). Not play-tested yet.

## 1.1 (2026-12-14)

### Why

1.0 let a pack use all 11 rounds, in any order, but each round still asked only the questions the game gives that
round type (six of them text only), and only Pie Fight and Eliminator revealed answers gradually. 1.1 adds no rules
of its own about question types: you choose, per round.

### Changed: Question Studio

- The round setup has a settings row for the selected round (2 to 4 and 5 to 8 players; solo rounds have none):
  **Questions in this round: Text, Pictures, Music, Video**, and **Gradual answers**.
- A round starts with the game's own settings for its type:

  | round type | questions | gradual answers |
  |---|---|---|
  | Point Builder, Trigger Finger, Fastest Finger First, High Stakes, Point Stealer | all four kinds | off |
  | Pass the Bomb, On the Spot, Boiling Point, Final Countdown | text | off |
  | Pie Fight, Eliminator | text | on |

- Changing a round's type gives it that type's settings. At least one kind of question stays on.
- A round with its own settings shows "· custom settings" in the list. "Restore defaults" restores them too.
- Stored in the project's `round_plans` as `{"type", "question_count", "settings": {"text", "picture", "music",
  "video", "gradual"}}`, only for a round whose settings differ from its type's. A plan without settings reads as
  before, and the released Studio ignores the extra key.
- With the mod on, the built pack gets `Generated/RoundFix` (`ENG/SCRIPTS/GENERATED/roundfix.clu`, bytecode like the
  pack's other scripts). It sets one global per multiplayer game, for example
  `BuzzRoundFix_p150PackGame4p = "PassTheBomb=9,Eliminator=17,PointBuilder=15"`: every round in order, with flags
  1 text, 2 pictures, 4 music, 8 video, 16 gradual. The pack's `Generated/RoundSetup` includes it first. Without the
  game mod it is an unused global, so the pack still plays as before. With the mod off, Studio builds packs as
  released.
- 8 new strings, translated in all 15 languages.

### Changed: the game (script mod)

One more script is wrapped, `answerbarsupport.clu`, and the library has two more hooks:

| hook | after | what it does |
|---|---|---|
| `AddRoundType` | `roundthemenames.clu` | As in 1.0, plus: the text-only flag (argument 17) is cleared for Pass the Bomb, Pie Fight, Final Countdown, Eliminator, On the Spot and Boiling Point, so a pack can give them pictures, music or video. |
| `GetRoundQuestionPlanScriptName` | `roundthemenames.clu` | When the current round's kinds of questions differ from its type's, the round's next plan include is replaced by a stored plan. The plan prefers only the allowed resource types (`QUORDER_ADDPREFERREDRESOURCETYPE`), in the eight preference orders of `RoundPlanPreferAssets`, then loops (`QUORDER_JUMPTOSTEP`). |
| `AnswerBarSupport` | `answerbarsupport.clu` (rebuilt on every include, so it is hooked again each time) | Gradual answers on for a round whose type doesn't have them: `PresentAnswers(10, 'RevealText')` as Pie Fight, and any text still typing is finished (`PauseAnswersTeletype` + `FinishAnswersTeletype`) before the answers are shown, obscured, withdrawn or unshuffled. Off for Pie Fight or Eliminator: their reveal shows the answers at once (`PresentAnswers(0.5)`). |

- **Which round is playing:** the pack game comes from its launch (`SetGameLaunch`, `p<N>PackGame*`). The round's
  entry is found by `GetCurrentRoundInGame()` and checked against `GetCurrentRoundName()`, which works whether the
  number counts from 0 or 1. If they don't match, the first round of that type is used.
- A pack without `Generated/RoundFix`, and every round left at its type's settings, plays as in 1.0.
- **The kinds of questions are a preference**, as in the game's own plans. While the pack has questions of the
  allowed kinds left for the round, it asks those; after that the game picks from what is left.

### Not included

- Random question order.

### For the developer

- Same approach as my copy's `round_types_policy` and `answer_reveal_policy` in `port/frontend_policy.cpp`. There, the
  mixed plan and the gradual reveal were fixed rules for some rounds. Here they follow each round's settings from
  the pack.
- Studio: `document.h/.cpp` (`RoundPlanEntry::settings`, `RoundSetting`, `defaultRoundSettings`, `roundSettings`,
  JSON), `pack_builder.cpp` (`roundFixSettings`, the include in `roundSetup`, `BuildRequest::roundSettings` set by
  `controller.cpp` while round-fix is on), `main_window.cpp` `openRoundPlans`.
- Tests:
  - `document_test` `roundFixKeepsEachRoundsOwnSettings`;
  - `builder_test` `writesRoundSettingsForTheRoundFixMod` (no file while off; the include and the globals while on);
  - `ui_test` `roundFixModShowsEachRoundsSettings` (hidden while off and for solo; defaults per type; the last kind
    stays on; saved);
  - the Lua library on LuaJIT and Lua 5.1 with stand-ins:
    - the plan swap only for changed rounds, with only the allowed types, then the original includes go through;
    - 0- and 1-based round numbers; another pack's game;
    - the reveal on, off and untouched; re-hooking a rebuilt `AnswerBarSupport`;
    - missing functions.
- Not tested yet: in the game on v0.3.27. In particular, the exact meaning of `GetCurrentRoundInGame()` and how a
  cleared text-only flag acts on a round that keeps its own text-only plan.

## 1.0 (2026-12-14)

### The problem

The game has 11 multiplayer round types, but a custom pack could not use them all:
1. **Studio** offered only the round types of the default plan plus Trigger Finger (8 of 11). On the Spot,
   Eliminator and Boiling Point could not be chosen.
2. **The game ignored the pack's round list.** Pack Game launches every pack with the game plan
   `GAMEPLAN_PACK_4P`/`_8P`. That is Point Builder: four rounds drawn from a fixed set, then the final. So whatever
   rounds and order the pack asked for, you got about six rounds, mostly Point Builder. A round type the pack didn't
   register also fell back to Point Builder.
3. **Some rounds need more players.** Each round type is registered with a minimum number of players
   (`AddRoundType` argument 16), so smaller games skipped those rounds. The game's own custom game mode already
   lowers every round to 2 (`SetRoundMinimumPlayersOverride(2)`); the packs didn't.

### Changed: Question Studio

- The round setup (Build pack step 1 with Studio Cleanup on, or `···` > Round plans…) offers all 11 round types for
  2 to 4 players: Point Builder, Trigger Finger, Fastest Finger First, **On the Spot**, Pass the Bomb, Pie Fight,
  **Eliminator**, **Boiling Point**, High Stakes, Point Stealer and Final Countdown.
- For 5 to 8 players the list has the same rounds except Pass the Bomb. The game's own 8-player rounds leave it out
  too.
- The three new names are translated in all 15 languages.
- A plan that uses the new rounds is kept in the project. With the mod off, Studio shows the default plan instead,
  as released, but it doesn't delete your plan unless you save a new one.

### Changed: the game (script mod)

Buzz Mod Manager wraps two of the game's scripts. The originals are kept next to them as `*_roundfix.clu` and run
first. A small library, `buzzroundfix.clu`, then adds two hooks:

| hook | after | what it does |
|---|---|---|
| `Menu.Callbacks.SetGameLaunch` | `NAVISLIDERMENU/menu_callbacks.clu` | A `p<N>PackGame*` launch with `GAMEPLAN_PACK_4P`/`_8P` uses `GAMEPLAN_DEFAULT`, which plays the pack's own `AddGamePlanRounds` list (as the Classic game does for its own games). Other launches are unchanged. |
| `AddRoundType` | `roundthemenames.clu` (which `roundtypes.clu` includes right before it registers the rounds) | The minimum number of players (argument 16) is capped at 2. All other arguments are passed on unchanged. |

**Why:** with both, a pack plays exactly the rounds and order you set in Studio, with any number of players from 2.
In my copy, a pack built this way played every round from start to finish.

The changes are made both in the disc's `GLOBALSCRIPTS.PAK` and in the update's `Patched/GLOBALSCRIPTS.SDAT.dec`
(when present). The scripts are Lua source, which the game's `IncludeScript` also loads. Every global is
type-checked first, so if something is missing the game is left unchanged rather than stopped by a Lua error.

### Not included

- Mixed media and gradual answers in more rounds: added in 1.1, as settings per round.

### For the developer

- In my copy these are port policies in `port/frontend_policy.cpp`: `pack_gameplan_policy`, run after
  `menu_callbacks`, and the minimum-player part of `round_types_policy`, run after `roundthemenames`. Here they are
  the same logic in Lua (`lua/buzzroundfix.lua`), so the mod needs no rebuild of the game.
- Studio (`studio::modOn("round-fix")`): `document.cpp` `roundTypesForMode`, and in `main_window.cpp` the
  `roundTypeLabel` names for Eliminator, On the Spot and Boiling Point.
- Tests:
  - `document_test` `roundFixModOffersAllElevenRoundTypes` (off: the released 8; on: 11, or 10 for 5 to 8 players;
    a stored plan is used only while on);
  - the Lua library was checked on LuaJIT and Lua 5.1, with stand-ins for the game's functions: the launch rewrite,
    other launches untouched, re-loaded menu callbacks, the cap and the argument count, installing twice.
- Not tested yet: a real game with a pack that uses all 11 rounds, on v0.3.27 (I can't play-test it here). On my
  copy the same logic was played through.
