# Point Stealer Reimagined

A mod for the **Point Stealer** round of Buzz! Quiz World Recomp, made for **v0.3.32-1**. Works with 2–4 and 5–8 local players, with English and Greek menu texts.

## How it plays

- **Everybody answers, in secret.** The question no longer ends at the first right answer. While the clock runs you only see who has answered; then all the answers are revealed together.
- **Only the fastest right answer steals.** That player gets the full tick. The other right answers get the outline tick.
- **Right answers are safe.** Only players who were wrong, or did not answer, can be robbed.
- **A theft is worth 600 points** instead of 300. A victim with less loses what they have, and the thief gets that amount.
- **Everybody right?** Nobody steals, and the fastest player gets 300 points.
- **Nobody right?** No theft and no points.

## Ties

When the fastest right answers have exactly the same time, nobody steals, even if somebody else was wrong. The tied players get a bonus instead:

| Tied players | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Points each | 150 | 100 | 80 | 60 | 50 | 50 | **1000** |

The game reads the buzzers once per frame, about every 17 ms, so presses within the same frame count as a tie.

## Choosing a victim

- **2–4 players:** press the victim's colour, as in the original round. If you pick a player who is safe, you choose again.
- **5–8 players:** the light moves over the players you can rob. Press the red buzzer when it is on your victim. This needs the [**Extended Rounds (5–8 players)**](<../Extended Rounds/README.md>) mod, which adds Point Stealer to games with 5–8 players. The theft is filmed with that mod's wide shots, so every player stays in view.

## Install

1. Download [PointStealerReimagined.buzzmod](https://github.com/eftsev/BuzzQWMods/raw/main/Point%20Stealer%20Reimagined/PointStealerReimagined.buzzmod).
2. Install it from **Mods** in BuzzSetup or **… → Mods** in Question Studio.
3. Make sure it is switched on and restart the game.

## Good to know

- Tested in the game with 3, 5, 6 and 8 players, using simulated button presses. Not tested with 2, 4 or 7 players, or on versions other than v0.3.32-1.
- Online games keep the original round, because the other side may not have the mod.
- The mod contains no game files. Its source is in [source](source).

[MIT](../LICENSE)
