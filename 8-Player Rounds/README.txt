8-PLAYER ROUNDS 0.17
===================
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3.1. NEEDS THE ROUNDFIX MOD ON.

Pass the Bomb, Pie Fight, Point Stealer and Eliminator with 5 to 8 players. The original game never
plays these four rounds in a 5 to 8 player game.

Install: this mod needs the Question Studio that comes with this Mod Manager package. If the Mod Manager
is already installed, run Install-ModManager.bat from this package again first (it updates Question Studio
and keeps your mods). Then copy this whole folder into BuzzPrepare\addons\ so it becomes
    BuzzPrepare\addons\8-Player Rounds\mod.json
Then open Question Studio > ... > Mod manager... and switch "RoundFix" and "8-Player Rounds" on.

While it is on:
  - Question Studio: the "5 to 8 players" round setup also offers Pass the Bomb, so with RoundFix it
    offers all 11 round types, as for 2 to 4 players.
  - Quiz Pack Game: choosing a pack now asks "2 to 4 players" or "5 to 8 players", as the Classic
    game does (5 to 8 needs a second set of buzzers connected, as in the Classic game). The original
    menu always started a pack's 2 to 4 player game, so its 5 to 8 player rounds were never played.
  - The game, only in 5 to 8 player games:
      Point Stealer   the question screen uses the 8-player layout. You pick the player to steal from
                      as in Buzz! The Ultimate Music Quiz: the other players' riser lights come on one
                      at a time, press the big red button while your victim's light is on. The camera
                      is one of the round's 8-player question shots (all 8 players on their risers),
                      and no other shot is used until the steal is over.
                      (The game's own choice uses the 4 colour buttons, one per seat, which can't
                      reach 8 seats.) The lights are white for every seat (a little dimmer than
                      the game's white); the stealer stands on green for the whole steal, and the
                      victim's light flashes red when picked. Players with no points stay dark and are skipped;
                      if nobody else has points, there is no steal. The stealer gains 300 points
                      and the victim loses 300 (or all they have, if less): nobody goes below 0.
                      Exactly that, every time: nothing else changes anyone's points. The score
                      panels show the new totals, with a "Lose 300" tab beside the victim and a
                      "Win 300" tab beside the stealer (in the game's language); the tabs are
                      absorbed into the players' boxes as in every other round, then the panels
                      slide to their new places: highest score on top, lowest at the bottom.
      Pie Fight       the throw shows the player being hit (the host's throw shots are made for the 4
                      seats of the 4-player stage, so the pie flew towards another player).
                      Points by finishing place, the same as Over the Edge (the game's own tables):
                        2 players  1000 0
                        3 players  1000 500 0
                        4 players  1000 500 250 0
                        5 players  1000 750 500 250 0
                        6 players  1000 800 600 400 200 0
                        7 players  1000 830 660 490 330 160 0
                        8 players  1000 840 720 580 440 300 160 0
                      The last player knocked out is 2nd, the first one out is last. Players knocked
                      out by the same pie share the better place. If the questions run out before
                      one player is left, the players still in are placed by lives left (same lives:
                      all 1st). These points apply in 2 to 4 player games too.
      Eliminator      Buzz stands at his usual spot instead of next to the 4-player stage's last seat.
                      The goo reveal shows the goo (the game's 8-player reveal camera is missing from
                      the stage, so the audience stayed on screen). Each fall gets one of three wide
                      shots made for the 8-player stage, never the same shot twice in a row.
      Pass the Bomb   the bomb holder no longer plays a mood animation after answering (the 4-player
                      game doesn't either): it took the body out of step with the bomb, so the bomb
                      floated or clipped. The bomb camera shows the holder's seat with the game's
                      8-player seat shot. The round has 3 bombs, as in the game (0.14 had 5;
                      the count is BuzzEightPlayer.bombs).
    Games with 1 to 4 players are not changed, except the Pie Fight points.
    Build and install your pack again after changing its rounds.

Status (0.17):
  Question screen  a 5-8 player game started with 2-4 players keeps the 4-player question tab (0.17;
                   before, the question and "select round" text were missing). Play-tested.
  Pie Fight points               Over the Edge points since 0.16, not play-tested yet. After updating, switch the mod off and
                                 on again in the Mod manager (0.14 changes two more scripts).
  Pass the Bomb   bomb animations fixed (approved in play test).
  Point Stealer   complete (approved after the tenth play test).
  Eliminator      ready (approved).
Known open problems:
  - Pie Fight with 8 players freezes (about the 11th pie) WITHOUT the "8P Pie Fight Fix" mod.
    Cause: the game's SPU command buffers (8 x 384 KB, sized for 4 players) overflow with 8
    characters, pies and cream. Not caused by this mod's scripts. FIXED by addons\8P Pie Fight Fix
    1.0 (doubles the buffers; full 8-player round confirmed 16 Dec 2026). Switch both on.
  - Rounds after the first were sometimes skipped in a test pack. Likely the pack ran out of questions
    (Pass the Bomb, Pie Fight, Final Countdown, Eliminator and Boiling Point ask up to 30 each); give the
    pack enough questions. Not confirmed yet.

The game part changes ten of the game's own scripts (menubranch_home.clu, questiontabsupport.clu,
quizsupportcode_host.clu, quizsupportcode_cameraangles.clu, quizsupportcode_eightplayercameras.clu, quizsupportcode_pointstealer.clu,
quizsupportcode_passthebomb.clu, quizsupportcode_piefight.clu, piefightround.clu, passthebombround.clu) in GLOBALSCRIPTS.PAK and in the patched
GLOBALSCRIPTS.SDAT.dec. Switching the mod off puts the originals back.

What changed and why: CHANGELOG.md.
