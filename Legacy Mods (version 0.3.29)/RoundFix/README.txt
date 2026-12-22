ROUNDFIX 1.3
============
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3.

Install: this mod needs the Question Studio that comes with this Mod Manager package. If the Mod Manager
is already installed, run Install-ModManager.bat from this package again first (it updates Question Studio
and keeps your mods). Then copy this whole folder into BuzzPrepare\addons\ so it becomes
    BuzzPrepare\addons\RoundFix\mod.json
Then open Question Studio > ... > Mod manager... and switch "RoundFix" on.

Updating from 1.2 or older: build your packs again with the new Question Studio. Older builds have no
round settings the quiz can read, so they play with the game's own settings.

While it is on:
  - Question Studio: the round setup (Build pack, step 1, or ... > Round plans...) offers all 11 round types:
    Point Builder, Trigger Finger, Fastest Finger First, On the Spot, Pass the Bomb (not for 5 to 8 players,
    as in the original game), Pie Fight, Eliminator, Boiling Point, High Stakes, Point Stealer and Final Countdown.
  - Question Studio, round settings: under "Round type" and "Number of questions", each round of the
    "2 to 4 players" and "5 to 8 players" plans has its own toggles:
        Questions in this round:  Text  Pictures  Music  Video      Gradual answers
    They start as the game plays that round (Pass the Bomb, Pie Fight, Eliminator, On the Spot, Boiling Point
    and Final Countdown: text only; Pie Fight and Eliminator: gradual answers). A round you changed shows
    "custom settings" in the list. At least one kind of question stays on. Solo rounds have no settings.
    "Gradual answers": the answers type in over 10 seconds while players can already answer, as in Pie Fight.
  - The game: a custom pack plays its own round list, in your order, with each round's settings, instead
    of the fixed four-round Point Builder plan; and every round can be played by 2 or more players.
    Build and install your pack again after changing its rounds.
The kinds of questions are a preference: a round asks the kinds you allowed while the pack has questions of
those kinds left for it. So give the pack enough questions of each kind you turn on.
The game part changes three of the game's own scripts (menu_callbacks.clu, roundthemenames.clu,
answerbarsupport.clu) in GLOBALSCRIPTS.PAK and in the patched GLOBALSCRIPTS.SDAT.dec. Switching the mod off
puts the originals back.

What changed and why: CHANGELOG.md.
