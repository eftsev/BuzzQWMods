# No Answer = Wrong Answer: changelog

Mod for Buzz! Quiz World Recomp **v0.3.27** (revision 5935311). Game only, no Question Studio part. Everything below
happens only while the mod is **on**; with it off, the game's scripts are as released, byte for byte.

## 1.0 (2026-12-17)

### Added: a player who doesn't answer counts as wrong (Over the Edge)

Over the Edge is the game's `Eliminator` round (`eliminatorround.clu`, scoring `LivesBased`). The judgement
(`AllowAllContestantsStillAliveToAnswerButOnlyOneIsRightAnyAnswerEndsQuestion`) takes the lives in the engine. The
round's `UpdateLocalContestantStats` then marks who lost one (`contestantStats[c].TakeALifeThisIteration`):

| this question | the game | with the mod |
|---|---|---|
| someone answered right | everyone else loses a life, also players who didn't answer | unchanged |
| someone answered wrong | only those who answered lose a life | unchanged |
| nobody answered | nobody loses a life (in the 1-player game, the player does) | **every player still in** loses a life, except a player on their last life: nobody falls for not answering |

**How:** the mod wraps `eliminatorround.clu` and hooks three of its functions:

| function | change |
|---|---|
| `UpdateLocalContestantStats` | Before it runs, the players still in (`AliveAtStartOfIteration`, lives > 0, not left) who didn't answer (`ContestantGaveAnswer`) lose a life (`RemoveOneLifeFromContestant`). This happens only when nobody answered at all (no right or wrong answer, `HasAContestantAnsweredCorrectlyThisIteration` / `HasAContestantAnsweredIncorrectlyThisIteration`, `ContestantGaveAnswer`), and never to a player on their last life. Then the round's own code marks them as wrong (`TakeALifeThisIteration`, `NumberOfIncorrectAnswers`) (nobody is knocked out by this rule). |
| `ZoomToRelevantContestantAndColourRisers` | Their riser plays the wrong-answer animation, with the reaction camera, goo ripple and crash (`PlayerRiser.OverTheEdgeWrongAnswerRiserAnim`). |
| `UpdateRiserColours` | Their riser goes from wrong back to neutral (`OverTheEdgeWrongAnswerToNeutralRiserAnim`). |

The round's own code does the rest from `TakeALifeThisIteration` and `EliminatedThisIteration`: it raises the riser one
step (`AscendContestantRisersBasedOnNumberOfLives`) and tips it when one life is left (`TiltNearlyEliminatedContestants`). All three functions decide by `ContestantGaveAnswer` and
`OverTheEdgeCommentary.HasAContestantAnsweredIncorrectlyThisIteration`, so while they run both say "yes" for these
players. Nothing else is changed: Buzz still says his "nobody answered" line, and the commentary and points are
unchanged.

**Rules as asked (2026-12-17):** the rules apply however many players are left. A player on their last life never
falls for not answering: they keep the life and the next question plays, so the round always has a winner. The
1-player game is unchanged: it already takes a life when the question isn't answered.
