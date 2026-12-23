# Even Higher Stakes

A mod for the **High Stakes** round of Buzz! Quiz World Recomp, **v0.3.31 or later**. Works with 2–4 and 5–8 local players, with English and Greek menu texts. It was called *Riskier Betting* before version 1.1.0.

## Bigger bets

| Button | Original bet | New bet |
| --- | --- | --- |
| Blue | 500 | **800** |
| Orange | 250 | **600** |
| Green | 100 | **400** |
| Yellow | 50 | **200** |

You win or lose exactly what you bet. As in the original game, a score never drops below 0, and a player who does not bet in time gets the lowest bet.

## Jackpot

A rare chance for the player in last place to bet **every point they have**. A big red button with a golden, sparkling frame appears next to their name and their buzzer light flashes. Pressing the red buzzer takes the offer: the frame turns red and shows the points at stake in gold. Picking a colour makes a normal bet.

- Each question of the round has its own chance:

  | Question | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | Chance | 1% | 3% | 5% | 7% | 7% | 5% | 3% | 2% |

- It comes up once per game, with one exception: **if it comes up on question 1, a second Jackpot is guaranteed on question 8**, or on the last question of a shorter round.
- The player needs more than 800 points. Below that, the normal top bet is already as good. The guaranteed second Jackpot has no such limit. A player with 0 points then plays for 1000 and has nothing to lose.
- You can switch it off in the mod's settings.

## Install

1. Download [EvenHigherStakes.buzzmod](https://github.com/eftsev/BuzzQWMods/raw/main/Even%20Higher%20Stakes/EvenHigherStakes.buzzmod).
2. Install it from **Mods** in BuzzSetup or **… → Mods** in Question Studio. It replaces Riskier Betting if you have it.
3. Make sure it is switched on and restart the game.

## Good to know

- The bets were tested in the game with 2 and 5 players, and the Jackpot button with 2 players. Other player counts, the chances per question and the second Jackpot were only simulated.
- Online games keep the original bets and have no Jackpot, because the other side may not have the mod. Online play has not been tested.
- The mod contains no game files. Its source is in [source](source).

[MIT](../LICENSE)
