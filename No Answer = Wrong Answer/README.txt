NO ANSWER = WRONG ANSWER 1.0
============================
For Buzz! Quiz World Recomp v0.3.27 with Buzz Mod Manager 0.3.

Install: copy this whole folder into BuzzPrepare\addons\ so it becomes
    BuzzPrepare\addons\No Answer = Wrong Answer\mod.json
Close the game, then open Question Studio > ... > Mod manager... and switch "No Answer = Wrong Answer" on.
Switch it off to play Over the Edge the game's own way again.

While it is on, in Over the Edge (2 to 8 players, however many are left):
  - Someone answers right first: everyone else loses a life (the game's own rule, unchanged).
  - Someone answers wrong first: only that player loses a life, not the ones who didn't answer
    (the game's own rule, unchanged).
  - Nobody answers at all: every player still in loses a life and plays the wrong-answer sequence
    (the riser turns red, rises one step, tips when one life is left). NEW.
  - Nobody answers, and a player is on their last life: that player keeps it and doesn't fall; the next
    question plays (the round must have a winner). Players with more lives still lose one.
The 1-player Over the Edge Challenge is not changed (there a question nobody answers already costs a life).

The mod changes one of the game's own scripts (eliminatorround.clu) in GLOBALSCRIPTS.PAK and in the patched
GLOBALSCRIPTS.SDAT.dec. Switching the mod off puts the original back.

What changed and why: CHANGELOG.md.
