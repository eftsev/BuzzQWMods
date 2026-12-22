# 8-Player Rounds: changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311). New: not in my copy of the project. It has a
**Question Studio** part and a **game** part. Everything below happens only while the mod is **on**, and the game part
only in a 5 to 8 player game. With the mod off, Studio and the game's scripts are as released, byte for byte.

**Needs RoundFix on.** RoundFix makes a pack play its own round list, and that list is how these rounds reach a 5 to 8
player game. The Mod Manager has no way to require another mod, so this is in the README.

## 0.17 (2026-12-20)

### Fixed: no question text with 2-4 players in a 5-8 player game

- **Reported:** a 5-8 player game started with only 2, 3 or 4 players showed no text in the top block: no question
  and no "select round" line. Answers, categories and sound were fine. 5-8 players and 2-4 player games were fine.
- **Cause:** the game picks its screen suite by the number of players
  (`GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() > 4` in QuizSupportCode and
  QuizSupportCode_RoundChoice), so a 5-8 game with 2-4 players uses the 4-player screens. The question tab hook
  switched `SetInFullMode_4UP` / `SetInClockMode_4UP` to the 8-player layouts whenever the game was a 5-8 game
  (`AmDoing8PlayerGame`), so the text went to a tab those screens don't show.
- **Fix:** `eightScreens()`: the 8-player layouts only with more than 4 players, the game's own rule. Point
  Stealer's score-panel sequence (`UI_AvatarInterface.DoStealingSequence`) uses the same check, as it is made for the
  8-player screens. Cameras, risers, seat lights, bombs and pies still go by the game type: the stage stays the
  8-player one.
- Tested with Lua 5.1 stand-ins (5-8 game with 3, 4, 5 and 8 players; 2-4 game). **Play-tested 2026-12-20:** a 5-8
  game with 2-4 players and one with 5 players both show the question and "select round" text.

## 0.16 (2026-12-20)

### Changed: Pie Fight scores like Over the Edge, in every game

The Pie Fight award by place now uses the engine's own **Over the Edge** tables, chosen by the number of players. The
last player standing gets 1000 and the first one out gets 0:

| players | 1st | 2nd | 3rd | 4th | 5th | 6th | 7th | 8th |
|---|---|---|---|---|---|---|---|---|
| 2 | 1000 | 0 | | | | | | |
| 3 | 1000 | 500 | 0 | | | | | |
| 4 | 1000 | 500 | 250 | 0 | | | | |
| 5 | 1000 | 750 | 500 | 250 | 0 | | | |
| 6 | 1000 | 800 | 600 | 400 | 200 | 0 | | |
| 7 | 1000 | 830 | 660 | 490 | 330 | 160 | 0 | |
| 8 | 1000 | 840 | 720 | 580 | 440 | 300 | 160 | 0 |

- Where the values come from: Eliminator scoring strategy, EBOOT 0x195664-0x195778 (a switch on the number of
  players) and the survivor's 1000 at 0x1952e0.
- Places are worked out as in 0.14: players still in first (all of them 1st, as in Over the Edge, when they have
  the same lives), then the knocked-out players, last out first; players out on the same throw share the better place.
- **Now also in 2-4 player games** (`BuzzEightPlayer.pieAllPlayerCounts`, on). The game's own 2-4 player award was
  1000 for the players still in, 500 and 250 for the last two knocked out, 0 for the rest. Set it to false for the
  0.14 behaviour (5-8 only).
- Tested with Lua 5.1 stand-ins (4 and 8 players, a shared place, two survivors). Not play-tested yet.

## 0.15 (2026-12-20)

### Changed: Pass the Bomb back to 3 bombs

At the user's request, `BuzzEightPlayer.bombs` is 3 again, the game's own count, so the hook leaves the round as it is.
The hook stays, so the count can be changed again in one place.

## 0.14 (2026-12-17)

### Changed: Pie Fight points by place, and 5 bombs in Pass the Bomb (5 to 8 players only)

| round | change (5 to 8 players only) |
|---|---|
| Pie Fight points | The game's award (engine scoring `PieFightPointsBased`) is given in the round's last question. `TidyUpAtEndOfPieFight` shows it (`UI_AvatarInterface.ShowScoresGainedSequential`). Right before that, the award is replaced with `BuzzEightPlayer.piePoints` by finishing place: **1000, 800, 600, 500, 400, 300, 200, 0**. The players still in come first (most lives first), then the knocked-out players, the last one out first. Players out on the same throw, or with the same lives left, share the better place. Knock-outs (no lives left, or left the game) are noted after each `DoPieFightInterface`. The totals at the round's start are noted in `AllocatePies`, which `piefightroundstart.clu` calls once. |
| Pie Fight points, how | `SetContestantIterationScore` adds its value to the total at once and keeps it as the question's score (EBOOT `0x420f8`, as for Point Stealer). So, per player, one call takes back the game's award for the whole round (total now minus total at the start), and a second call gives the new award. The total ends up as the start total plus the new award, and the score panels show the new award. The answered state is set from the new award (players with 0 show no gain), as `TidyUpAtEndOfPieFightIfSomebodyWon` does from the game's. The same applies when the questions run out (`TidyUpAtEndOfPieFightIfNobodyWon`). |
| Pass the Bomb bombs | `passthebombroundstart.clu` sets `NumberOfBombsInRound = 3` and `BombsPlayed = 0`, then loads `passthebombround.clu`. That script's wrapper calls `install()`, which raises the count to `BuzzEightPlayer.bombs` = **5** while it is still 3 with no bomb played and the round is `PassTheBomb`. The round's own checks use the variable: Buzz's "last bomb" line before the last one, the round's end after the last explosion, and the end music. The round still ends early if its questions run out (`AddRoundType` gives Pass the Bomb at most 30), so a pack needs enough questions for 5 bombs. |

Two more scripts are wrapped for this: `piefightround.clu` (it defines `TidyUpAtEndOfPieFight`) and
`passthebombround.clu`. After updating, switch the mod off and on again in the Mod manager. Not yet play-tested.

## 0.13 (2026-12-16)

### Pass the Bomb animations with 5 to 8 players

Reported: the characters' bomb animations (holding, throwing, catching) were out of step with the bomb with 5 to 8
players: gaps, clipping, wrong timing, for almost every character, native ones too (Knight), on every seat. The same
characters are right in a 4-player game.

Ruled out first (game files and EBOOT, the same in 4- and 8-player games): every character stands on
`MODEL_SET_STAGERISER_<seat>` at `DUMMYNODE_CONTESTANT_POSITION` (engine `0x435d8`) and the bomb is put on the same
node; 8-player seats 3-6 are the 4-player seats 1-4 (`DU.BZ9_FCRISER_8PLAYER_03..06` = `_4PLAYER_01..04` in
`Mix_Set.emo`, no scale; 0.3's "15 degrees apart" was a misreading); the engine's bomb idle (`BombIdleAnimator`)
finds the holder by seat among all 8 contestants. A test build that filmed seats 3-6 with the 4-player bomb camera
didn't change the animations and was removed: the bomb camera stays the 8-player seat shot.

### Cause (found in play test)

With 5 to 8 players the bomb holder plays a mood animation after each answer (pleased when right, upset when
wrong); in a 4-player game they don't. During the mood the body leaves its bomb animation while the bomb goes on with
its own, so when the body comes back the two are out of step. After each answer the round calls
`UI_AvatarInterface.ShowTicksOrCrosses(true, false)`; for the player who answered, `ShowTickOrCross` calls
`ActivateContestantAnsweredCorrectlyBehaviour` / `ActivateContestantAnsweredIncorrectlyBehaviour`
(`ui_avatarinterface.clu`). The scripts are the same in 4- and 8-player games, so it is the engine that leaves the
mood out for the 4-player bomb holder.

### Fixed

| round | change (5 to 8 players only) |
|---|---|
| Pass the Bomb animations | While the bomb is on stage (`PassTheBomb.bombModelAdded`), `ActivateContestantAnsweredCorrectlyBehaviour` and `ActivateContestantAnsweredIncorrectlyBehaviour` do nothing for the bomb holder (the contestant on `PassTheBomb.currentBombSeatIndex`), as in a 4-player game. Tick or cross, audience, sounds and points are unchanged; other players and other rounds are unchanged. Approved in play test. |

## 0.12 (2026-12-15)

### Tenth play test (with 0.11)

Points and order right. Two small things: after flipping into the box, the Win/Lose tab stayed visible (empty, beside
its old row) while the panels slid to their new places; Buzz said nothing after the steal (in 2 to 4 player games he
comments on it).

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer tabs | Other rounds leave the tab where its row is and move it with the row; the steal's panels slide right after, so the flipped tab was left behind. | Each tab is hidden (`Hide_AvatarBody`) the moment its flip ends: the flip's length is `Animation.GetDuration(_UI_ScorePanel_Off)` (0.33 s if the game can't tell). |
| Point Stealer commentary | The round suggests Buzz's lines (`PointStealerCommentary.SuggestPostStealCommentary` -> `SuggestComment(speech id, player)`) and plays one with `PlayCommentContextSpecifiedFreeContext('COMMENT_CONTEXT_FREE2')`. With 5 to 8 players that played nothing: in the engine (comment play at `0x3e768`) a global switch makes it refuse; what sets it after the mod's buzz choice wasn't found. | While the steal runs, the suggested lines are noted; if the game plays none (the call returns false), the last suggested one (the checks go from general to specific) is played as the round plays its hurry line: `OpenFixedSpeech(id, player)` + `StartSpeechWhenLoaded`. If the game plays one, nothing is added. |

## 0.11 (2026-12-15)

### Ninth play test (with 0.10)

| round | result |
|---|---|
| Point Stealer | points sometimes not counted right, and the panel order wrong. |

### Cause, found in the game's code

The mod's points rested on a wrong idea of `SetContestantIterationScore`. Read in the game's EBOOT (the contestant
method it calls, at `0x420f8`), it **adds** the value to the player's total at once (field `0xd4`; the total that
`GetContestantTotalPointsForGame` and `_AsAString` return is `0xd4 + 0xd8`), never below 0 (a loss is cut to what the
player has), and keeps the value as the question's score only when the question has a score record
(`GetContestantIterationScore` reads that record, else 0). Nothing waits for `CloseIteration`.

So 0.9/0.10's "set, read back, set again until it holds, again before CloseIteration" added the steal several times
whenever the question had no record (the read-back stayed 0): e.g. the stealer +2400 and the victim down to 0. And the
totals the mod showed during the steal (total before the steal +/-300, 0.6-0.10 in other forms) were added on top of
totals that already had the steal, so the panels were sorted by wrong numbers. (The +600/-600 of 0.7 was this display
adding the steal a second time; the explanation in 0.8's notes, "the engine keeps a steal even", was wrong.)

### Fixed

| round | change (5 to 8 players only) |
|---|---|
| Point Stealer points | One call per player, nothing else: victim -300, stealer +300 (`SetContestantIterationScore`, then `CalculatePositions`). A victim with less than 300 loses what they have and the stealer gains the same. No read-back, no `CloseIteration` hook. |
| Point Stealer panels | The totals aren't touched: the engine's own are already right, so the panels show them and `UpdateRankings` sorts by them (highest on top). Only the question's score reads -300 / +300 for the two players while the steal runs, for the game's own sequence when it is used as the fallback. |

## 0.10 (2026-12-15)

### Eighth play test (with 0.9)

Points and the two tabs right. Two finishing touches asked for.

### Changed

| round | before | now (5 to 8 players only) |
|---|---|---|
| Point Stealer lights | Before the choice the round lights every other player's pad in seat order (`PointStealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder`), so players who can't be stolen from (0 points) were lit white too, which looked as if they could be picked. | Only the players who can be stolen from are lit (the selector's own list); the others stay dark throughout. |
| Point Stealer tabs | The two tabs were simply hidden at the end. | They leave as in every other round (`UI_AvatarInterface`'s scoring sequence): each tab flips into its player's box (`_UI_ScorePanel_Off`), its texts go 0.15 s later, then the box bounces and shows the new total (`_UI_ScorePanel_ShaderOff` on the tab); the stealer's row follows the victim's by 0.2 s. The totals now change at that moment, as in the other rounds. |

## 0.9 (2026-12-14)

### Seventh play test (with 0.8)

| round | result |
|---|---|
| Point Stealer | the points were still wrong, differently from steal to steal: sometimes right, sometimes -300 / +600, sometimes -600 / +300. The rule is strict: one player +300, one player -300, nothing else. Score board: two tabs are wanted, "Win 300" beside the stealer and "Lose 300" beside the victim. |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer points | 0.5-0.8 *added* the steal to the question scores as they were. The engine's own Point Stealer scoring also writes them (it keeps a steal even, and can give a player points before the pick), so whatever it had written was added on top, differently from steal to steal. | The question scores are set to fixed values: stealer +300, victim -300, everyone else 0. They are read back and set again until they hold, once at the pick and again just before the round's `CloseIteration` (hooked; only when a steal is waiting, only in a 5-8 player game), so nothing the engine does in between counts. Still: a victim with less than 300 loses only what they have, players on 0 can't be picked. |
| Point Stealer score board | 0.8 used the game's 4-player sequence: one tab that shows "Lose 300", spins to "Win 300" and moves to the stealer's row. | A 5-8 player sequence: the victim's total goes down (red) and a "Lose 300" tab appears beside them; then a "Win 300" tab appears beside the stealer and their total goes up (green); both tabs stay on screen together, then go away before the panels slide to rank order. Texts are the game's own (`AvatarLosePoints` / `AvatarWinPoints`), so in the game's language; sounds and timing as the game's sequence. If anything it needs is missing, 0.8's way runs instead. |

## 0.8 (2026-12-14)

### Sixth play test (with 0.7)

| round | result |
|---|---|
| Point Stealer | the stealer gained 600 and the victim lost 600, and a victim could go below 0. The score panels' animation and order were wrong (highest score must be on top, lowest at the bottom). Asked for: a green pad under the stealer during the steal; the white pads a little less bright; the victim's flashing pad red. |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer points | Point Stealer's scoring keeps a steal even: setting one player's question score (`SetContestantIterationScore`) sets the other side's too. 0.5-0.7 set the stealer's (+300, which also made the victim's -300) and then the victim's as "its score - 300" (-600, which also made the stealer's +600). That is why a victim with 300 ended on -300. | The victim's question score is set, both are read back, and only a side that isn't right yet is set: +300 / -300 whichever way the engine keeps them even. The amount is at most 300 and at most what the victim has, so nobody goes below 0. |
| Point Stealer score panels | During the steal the totals were "total + question score where the engine holds nothing to add", which depended on the engine's internal state and on the doubled scores; the re-sort (`UI_AvatarInterface.UpdateRankings`, by `GetContestantTotalPointsForGame`) didn't get the new order. | From the pick to the end of the steal every total is the total from before the steal, +300 for the stealer and -300 for the victim (the totals `CloseIteration` will make), for both the panels' text and the re-sort; question scores read during the steal are the ones set. So the win/lose shows the right numbers and the panels slide to rank order: highest on top, lowest at the bottom. Afterwards the game's own functions are back. |
| Point Stealer "+300" tab | In the 2 to 4 player game the victim's tab ("-300", spun to "+300") slides to the stealer's row (`ANIMATION_GUI_SCORE_PANEL_UP_n` / `_DOWN_n`). Quiz World has those slides for the 4-player rows only, so 0.4-0.7 left the move out and the tab stayed on the victim's row. | The tab is moved to the stealer's row (`DUMMYNODE_GUI_SCORE_PANEL_8_0n`, the 8-player rows the game positions panels with), and back to the victim's row after the sequence so it is in the right place next time. |
| Point Stealer lights | - | The stealer's pad is green from the start to the end of the steal (as Buzz! The Ultimate Music Quiz does); the victim's pad flashes red when picked (and goes off from red); `SHADER_ANIM_POINTSTEALER_*_GREEN` / `_RED` and `ANIMATION_SET_STAGERISER_GREEN_*` / `RED_*` are in the stage. |
| Point Stealer white | The pad's white (`SHADER_ANIM_POINTSTEALER_BLACK_TO_WHITE`) has no dimmer in the game. | Each riser has 4 lamps (`MODEL_SET_STAGERISER_LIGHT_1..4_PL<seat>`); during the steal the white uses 3 of them (`BuzzEightPlayer.whiteLamps`). Other colours and other rounds are unchanged. |

## 0.7 (2026-12-14)

### Fifth play test (the game still had 0.5 on: 0.6 had been copied but the mod not switched off and on)

| round | result |
|---|---|
| Point Stealer | the steal didn't always stay on the approved angles; lights still blue/orange/green/yellow (0.5); panels didn't show the steal (no change of places). |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer camera | The round cuts away during the steal (commentary reactions and the like). | From the stealing camera to the end of `PointStealer.DoPointStealingInterface`, `Studio.SetCamera` only takes the round's 8-player question shots (`CAMERA_QUESTION_NONASSET_ASSETPOSITION_01..03_PARENT_8P`, the angles approved in play test 3); every other cut is left out. |
| Point Stealer panels | After the steal the round calls `UI_AvatarInterface.UpdateRankings`, which slides the 8-player panels to their new places (`ANIMATION_GUI_AVATARINFO_UP_8_n` / `_DOWN_8_n`, in the game). It orders them by `GetContestantTotalPointsForGame`, which doesn't have the steal yet (question scores until `CloseIteration`), so nothing moved. | For the whole steal (the win/lose sequence and the re-sort) both the total and the shown total include the question scores (0.6 did it for the sequence only). Afterwards the real totals are back; `CloseIteration` makes them the same. |
| Point Stealer lights | 0.6's white lights hadn't been loaded. | Unchanged from 0.6. |

## 0.6 (2026-12-14)

### Fourth play test (with 0.5)

| round | result |
|---|---|
| Eliminator | ready. |
| Point Stealer | camera and points approved. Asked for: white lights for every seat; no steal from a player with 0 points (skipped by the lights); the victim's last points (under 300) taken; the score panels' win/lose during the steal weren't right. |
| Pie Fight | skipped by the game (as Pass the Bomb in an earlier test). |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer lights | `PointStealer.MapSeatToFloorColour` gives seats 1-3 blue, orange, green (the colour buttons) and every other seat yellow. | Every seat `WHITE` (the stage has `SHADER_ANIM_POINTSTEALER_..._WHITE`). Also the game's seat-order flash before the choice. |
| Point Stealer victims | 0.5 cycled through every other player. | Players with 0 points are left out of the lights. If no other player has points, `PointStealer.DoPointStealingInterface` is left out: the drum roll stops (`OTE_DrumRoll_Stop`, as when the game's own choice ends without a victim) and the round goes on. A victim with under 300 loses what they have (already in 0.5). |
| Point Stealer score panels | The panels show `GetContestantTotalPointsForGame_AsAString`: in the engine the stored total plus points it holds to add (contestant fields `0xd8` + `0xd4`), not the question scores (`0x100`) where the mod puts the steal until `CloseIteration`. So the win/lose showed the old totals. | While `UI_AvatarInterface.DoStealingSequence` runs, each total is shown with its question score added (only where the engine holds nothing to add, so nothing counts twice). The panels' slide up/down stays out: Quiz World has those moves for 4 panels only. |

### Not fixed yet

- Pie Fight and Pass the Bomb skipped. Not caused by this mod's 8-player code as far as can be checked: the pack lists Pie Fight for 5-8 players, the round scripts and the game update's copies have no player limit, and AddRoundType registers both like Boiling Point (which the game plays with 8). Most likely the pack's questions: both rounds take text questions only and can ask up to 30, the test pack's categories have 1 to 9. To be checked with a bigger pack.
- Pie Fight freezing after the 3rd player is out (0.2).

## 0.5 (2026-12-14)

### Third play test (with 0.4)

| round | result |
|---|---|
| Eliminator | goo reveal and varied fall shots good; the riser close-up was too close (it happened to film the last fall). |
| Point Stealer | no crash. The selection camera wasn't right (the tester sent screenshots of acceptable angles: the round's 8-player question shots, the wide side shot, the high shots); the points didn't move. |
| Pie Fight | not tested. |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer points | The game's choice is a judgement (`AllowActiveContestantToSelectAnotherContestant`, in `quizsupportcode_judgements.clu`: `SelectAnswerJudgementStrategy('SingleContestantSelectingAContestant')`). The engine's scoring for the round (`PointStealer`) moves the points when that judgement picks a victim. The buzz judgement this mod uses picks none, so nothing moved. | After the pick: the stealer's question score +300, the victim's -300 (`SetContestantIterationScore`, `CalculatePositions`, as Pass the Bomb's script sets its -300); the round's `CloseIteration` adds them to the totals, as for the game's steal. Point Stealer doesn't allow negative scores, so a victim loses at most what they have. The amount is `BuzzEightPlayer.stealAmount`: 300, as in the game's 4-player steal (checked in play; the engine's value wasn't found in the binary). |
| Point Stealer camera | 0.4: On the Spot's selection shot, then a pan to the victim. | The round's own 8-player question shots (`CameraAngles.AnimateNonAssetCamerasForRoundThatHasAssets`: the next of `CAMERA_QUESTION_NONASSET_ASSETPOSITION_01..03_8P`), the angles in the tester's screenshots; no pan. |
| Eliminator falls | The riser shot (`CameraAngles.OverTheEdgeAnimateReactionCamera`) is a close-up. | Removed: three shots (two wide, the contestants shot), still never the same twice in a row. |

### Not fixed yet

- Pie Fight freezing after the 3rd player is out (needs the exact moment).
- Pass the Bomb.

## 0.4 (2026-12-14)

### Second play test (with 0.3)

| round | result |
|---|---|
| Eliminator | the goo reveal still showed the audience. The wide fall shots are good, but there are only two, and two falls in a row on the same shot look like a jump back. |
| Point Stealer | the camera looked at the video wall, so the riser lights couldn't be seen; the game still crashed to the desktop when the victim was picked. |
| Pie Fight | not tested. |

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer crash | `UI_AvatarInterface.DoStealingSequence` builds the panel move's name from `_UI_ScorePanel_Base`. `Use4PlayerSuite` sets it (`ANIMATION_GUI_SCORE_PANEL`); `Use8PlayerSuite` doesn't (no 8-player round of Quiz World moves panels), so in an 8-player game the name can't be made and the script stops: the game closes. 0.3's skip of the move came after that point (and 0.2 crashed the same way). Music Quiz's version is the same sequence with `_8P` added to the move's name. | While the steal sequence runs, `_UI_ScorePanel_Base` has its 4-player value and the move (`ANIMATION_GUI_SCORE_PANEL_UP_n` / `_DOWN_n`, made for the 4-player panels) is skipped; both are put back afterwards. Works whether `AvatarInteraction` is a script table or an engine object. `UI_AvatarInterface.UpdateRankings` re-sorts the panels right after, as before. |
| Point Stealer camera | 0.3 used `eightPlayerCameras.SetContestantsCamera`, which showed the video wall. | On the Spot's 8-player selection shot (`eightPlayerCameras.OnTheSpotStaticCamera`, `CAMERA_ONTHESPOT_CONTESTANTSELECT_8P`): all 8 risers, made for lights picking a player. When the victim is picked, On the Spot's pan to that player (`OnTheSpotPanToContestantCamera`). On the Spot is in the game's own 8-player plans, so both are used in normal 8-player games. |
| Eliminator goo reveal | `eightPlayerCameras.OverTheEdgeAnimateIntroCamera` uses `CAM_BZ9_OTE_INTRO_CAM_8PL`, which isn't in Quiz World's stage (`Mix_Round_Cameras`): the audience shot from the round's start stayed on screen. | The 4-player goo reveal (`fourPlayerCameras.OverTheEdgeAnimateIntroCamera`, `CAM_OTE_INTRO`, which exists). |
| Eliminator falls | Quiz World's stage has only two 8-player fall cameras (`CAM_BZ9_OTE_THROW01/02_PEDESTAL_8PL`); the game also shows one of them just before the falls. | Each fall gets one of four shots, never the camera on screen just before: the two wide shots (`CAMERA_OVERTHEEDGE_THROW1_8P`, `_THROW2_8P`), Eliminator's 8-player contestants shot (`CAMERA_OVERTHEEDGE_QUESTION1_8P`), and Eliminator's riser shot on the falling player's seat (`CameraAngles.OverTheEdgeAnimateReactionCamera`, placed on any seat's riser). |

How the missing cameras were found: the stage's camera files (`Global/GRAPHICS/MIX_SET/*.emo`) were checked for every
camera `resourcenames.clu` names. Of the 8-player Eliminator cameras only the goo reveal's is missing.

### Not fixed yet

- Pie Fight freezing after the 3rd player is out (needs the exact moment).
- Pass the Bomb.

## 0.3 (2026-12-14)

### First play test (5 to 8 players, with 0.2)

| round | result |
|---|---|
| Eliminator | playable start to finish. Buzz stood next to the 4-player stage's last seat, in among the contestants; the fall shots were made for 4 players; the shot after the goo looked confused. |
| Pie Fight | the pie flew towards another player in the throw shot and then landed on the right one; the game froze once 3 players were out. |
| Point Stealer | used the crosshair; the camera was off when stealing; the game crashed to the desktop as soon as the steal was made. |
| Pass the Bomb | didn't start: the round fell back to another one. |

### Buzz! The Ultimate Music Quiz, looked at for this

The tester suggested borrowing from Music Quiz, which plays Point Stealer with 8 players (its `UniversalSet8P`) and
has 8-player shots for Pie Fight and Point Stealer. What carries over and what doesn't:

- Its 8-player Pie Fight and Point Stealer shots are single cameras of its own stage (`DUM_CAM_PF_CLOSE_UP_8PL`,
  `DUM_CAM_PS_CLOSE_UP_8PL`); Quiz World's stage has no such cameras, so Quiz World's own 8-player shots are used.
- Its Point Stealer choice (riser lights in turn, the stealer buzzes) uses an engine judgement Quiz World's engine
  lacks (`AllowPickingContestantToBuzz`; Quiz World's judgement list has no picking mode), so the same choice is
  built from Quiz World's own pieces.
- Its 8-player score-panel slides (`ANIMATION_GUI_SCORE_PANEL_8P_UP_1..7`, `_DOWN_1..7`) are animation assets of its
  GUI; Quiz World has only `ANIMATION_GUI_SCORE_PANEL_UP_1..3` / `_DOWN_1..3`.
- Its Pie Fight throw with 8 players places the throw camera on the 8-player riser dummies
  (`DU.BZ9_FCRISER_8PLAYER_0n`); Quiz World's stage has those too, but its throw animations are made for the host's
  4-player spots.
- Quiz World's stage: the 8 seats sit every 15 degrees (`Mix_Set.emo`, `DU.BZ9_FCRISER_8PLAYER_01..07` at 37.5 to
  -52.5 degrees), the 4-player seats elsewhere (`DU.BZ9_FCRISER_4PLAYER_01` at 52.5 degrees), so the host's 4 throwing
  spots can't serve 8 seats.

### Fixed

| round | cause | change (5 to 8 players only) |
|---|---|---|
| Point Stealer crash | After a steal `UI_AvatarInterface.DoStealingSequence` slides the score panels with `ANIMATION_GUI_SCORE_PANEL_UP_<places>` / `_DOWN_<places>`. With 4 players a panel moves at most 3 places; with 8 up to 7, and `_UP_4`..`_7` don't exist. | `AvatarInteraction.DoAnimation` skips these slides; `UI_AvatarInterface.UpdateRankings`, which the round calls right after, puts the panels in order. |
| Point Stealer choice | 0.2's crosshair. | As in Music Quiz: the other players' riser lights (`PointStealer.turnOnSpecificRiserFloor`) come on one at a time in seat order, 1 s each; the stealer buzzes; hurry line after 15 s; the lit player is taken after 30 s. |
| Point Stealer camera | `eightPlayerCameras.AnimatePointStealerStealingingCameras` is an empty stub ("Eight Player - PointStealer Not In SP"). | Filled with `eightPlayerCameras.SetContestantsCamera(false)`, the 8-player shot of all the players. |
| Pie Fight throw | `CAMERA_PIE_THROW_n` and the flying pie are animated from the host's 4-player spots `DUMMY_PIE_FIGHT_01..04`. | The throw shows the victim (the game's 8-player seat shot, as for Pass the Bomb) instead of `CAMERA_PIE_THROW_n`. |
| Eliminator host | `Host.SetToRoundPosition('Eliminator')` = `DUM_SET_HOST_POS_OTE`, next to the 4-player stage's last seat. | The host's usual spot (`'Default'`, with its own commentary camera). |
| Eliminator fall | `CameraAngles.SetOverTheEdgeCustomThrowCamera` / `OverTheEdgeCustomThrowCamera` use each character's own camera (`CAMERA_OVERTHEEDGE_ELIMINATION_<CHARACTER>`), made for the 4-player stage. | The game's 8-player Eliminator shot, `eightPlayerCameras.OverTheEdgeStaticMovementReactionCamera`. |

New hooks after `quizsupportcode_host.clu`, `quizsupportcode_cameraangles.clu` and
`quizsupportcode_eightplayercameras.clu` (which rebuild those tables when included again).

### Not fixed yet

- Pie Fight freezing after the 3rd player is out: nothing in the round's scripts counts to 3 (each player has 2
  lives, the round ends with 1 player left, enough pies are made for 8 players). Needs the exact moment.
- The shot right after the goo, if it wasn't the fall shot: Eliminator then shows the audience
  (`CameraAngles.AnimateRandomAudienceReactionCamera`), as with 4 players.
- Pass the Bomb.

### Tests

The Lua library test also checks the riser-light choice (order, skips, buzz, hurry at 15 s, 30 s limit), the
skipped score-panel slides, the stealing camera, the Eliminator host and fall shots, the Pie Fight throw shot, and
that none of these change a 4-player game.

## 0.2 (2026-12-14)

### The problem

With 0.1, a pack built with a 5 to 8 player round plan still started as a 2 to 4 player game: only 4 players could
join. The Quiz Pack Game menu (`menubranch_home.clu` `Menu.Home.GetPackList`) starts each pack directly with
`Menu.Callbacks.SetGameLaunch {'GAMEPLAN_PACK_4P', GetPackInfo4PlayerGameName(id), false}`. It has no 5 to 8 player
path, and the game has no `GetPackInfo8PlayerGameName`. The pack's 5 to 8 player game (`p<N>PackGame8p`, which every
pack registers) was never started, so the round plan Studio writes for it was never played, even in the released game.

### Changed: the game (script mod)

| hook | after | what it does |
|---|---|---|
| `Menu.Home.GetPackList` | `NAVISLIDERMENU/MENUS/menubranch_home.clu` | While the pack list is built, each pack entry `{'GAMEPLAN_PACK_4P', 'p<N>PackGame4p', false}` becomes what the Classic game uses: `Menu.Home.SetGameLaunchParams` with `{'GAMEPLAN_PACK_4P', 'p<N>PackGame4p', 'GAMEPLAN_PACK_8P', 'p<N>PackGame8p'}` and the `Menu.Home.BuildMenu` sub-menu ("2 to 4 players" / "5 to 8 players", 5 to 8 greyed out with only one set of buzzers). RoundFix then turns either launch into `GAMEPLAN_DEFAULT`, which plays the pack's own round list for that game. "Play all packs" and other menus are unchanged. |

- Tests: the Lua library test also checks the pack entry, the untouched "Play all packs" entry, and that other menus
  are unchanged afterwards.

## 0.1 (2026-12-14)

### The problem

The game's own 5 to 8 player game plans use only Point Builder, Fastest Finger First, Boiling Point, High Stakes,
Trigger Finger and Final Countdown, plus On the Spot online (`gameplans.clu` `GAMEPLAN_STANDARD_8P`/`_PICKASYOUGO_8P`,
`gamesetup.clu` `*Game8p` and `NetworkGame`). Four rounds are never played with 5 to 8 players. Their scripts were
partly made ready for it, but not finished:

| round | ready for 8 players in the game | missing |
|---|---|---|
| Eliminator | 8-player cameras (`eightPlayerCameras.OverTheEdge*`, `CAMERA_OVERTHEEDGE_*_8P`, registered in `resourcenames.clu`); risers handle 8 players | nothing found |
| Pie Fight | 8-player question screen (`SetInFullMode_8UP`/`SetInClockMode_8UP`); the victim is picked with a moving crosshair, so any seat works | the host's throw spots `DUMMY_PIE_FIGHT_01`..`04`, one per 4-player seat |
| Pass the Bomb | 8-player question screen; the bomb follows the player's riser | the bomb camera moves `ANIMATION_CAMERA_PASSTHEBOMB_P01`..`P04` and the pairs between them only |
| Point Stealer | the stealing floor lights go through all seats | no 8-player question screen (always `_4UP`); the victim is picked with the colour button of the victim's seat (`AllowActiveContestantToSelectAnotherContestant`), and `MapSeatToFloorColour` has 4 colours (seats 1 to 3 blue, orange, green; every other seat yellow) |

### Changed: Question Studio

- The "5 to 8 players" round setup also offers Pass the Bomb (Studio left it out, as the game's own 8-player plans do).
  With RoundFix that makes all 11 round types, the same list as for 2 to 4 players. Without RoundFix: the released
  list plus Pass the Bomb.

### Changed: the game (script mod)

Buzz Mod Manager wraps four of the game's scripts (0.2: five, see above). The originals are kept next to them as `*_8prounds.clu` and run
first. A small library, `buzzeightplayer.clu`, then adds these hooks, all checking `AmDoing8PlayerGame()`:

| hook | after | what it does with 5 to 8 players |
|---|---|---|
| `QuestionTabSupport.SetInFullMode_4UP`, `SetInClockMode_4UP` | `questiontabsupport.clu` | Use the `_8UP` layouts. Every round the game plays with 8 players already picks `_8UP` itself, so only rounds that ignore the player count are affected (Point Stealer). |
| `PointStealer.RunPointStealingJudgement` | `quizsupportcode_pointstealer.clu` | The victim is picked as in Pie Fight: `UI_AvatarInterface.ShowPieFightTarget` moves a crosshair over the other players in seat order (0.8 s each), and the stealer buzzes (`AllowActiveContestantToBuzz`, `BuzzerSounds.SetToBuzzerButtonOnly`). The host's hurry line (`802350001`) plays after 10 s, as in the original; after 30 s the player under the crosshair is taken. The victim is set as the active contestant (`SetActiveContestantIndex`), as the original judgement leaves it. |
| `Studio.SetCamera` and `ModelAnimation.StartAnimation`, for `CAMERA_PASSTHEBOMB` only | (any of the four scripts) | The bomb camera shows the seat with the bomb with the game's own 8-player seat shot: `CAMERA_CONTESTANTS_COMMENTARY` on `MODEL_SET_STAGERISER_<seat>`, as `eightPlayerCameras.CutToCommentReactionCamera` does. A move `..._P06_P08` shows seat 8; the camera shake of the 4-player rig is skipped. |
| `Model.SetPosition`, for `DUMMY_PIE_FIGHT_05`..`08` only | (any of the four scripts) | The host throws from `DUMMY_PIE_FIGHT_0<seat - 4>`, the 4-player seat on the same side. The pie follows the victim's model, so it lands on the right player. |

Eliminator is not changed. Games with 1 to 4 players are not changed. Every global is type-checked, so if something
is missing the game is left unchanged rather than stopped by a Lua error.

### Not known yet (needs a play test)

- Whether the 8-player stage puts seats 1 to 4 where the 4-player stage does. If not, Pie Fight's host spots are off
  for every seat. Pass the Bomb isn't affected, because its seat shot follows the seat itself.
- Whether a buzz after `AllowActiveContestantToBuzz` ends the wait in Point Stealer as it does in Pie Fight.
- Whether Eliminator needs anything at all.

### For the developer

- Same approach as RoundFix: Lua hooks after includes, no rebuild of the game. Source: `lua/buzzeightplayer.lua`.
- Studio (`studio::modOn("eight-player-rounds")`): `document.cpp` `roundTypesForMode` keeps Pass the Bomb for `8p`.
- Tests:
  - `document_test` `eightPlayerRoundsModOffersPassTheBombForEightPlayers`;
  - the Lua library on LuaJIT and Lua 5.1 with stand-ins:
    - nothing changes in a 4-player game;
    - the screen layouts;
    - the victim crosshair in seat order, skipping the stealer and players who left, the buzz, the hurry line and
      the time limit;
    - the bomb seat shots and the skipped shake;
    - the pie spots;
    - re-hooking rebuilt tables, missing functions.
