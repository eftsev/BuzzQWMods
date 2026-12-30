PLAYER PROFILES 1.3
===================
For Buzz! Quiz World PC v0.3.32-1 with Studio Patches Manager 1.9 or later. Question Studio only; the game is not changed.

Install: copy this folder into BuzzPrepare\patches\, then in Question Studio: ... > Studio patches..., and
switch it on. Then: ... > Player profiles...

Every player is a card with the picture of the default look, or without one, of the skin used most (the
latest one before the first finished game). Click a card for the details; hold Ctrl to choose several. "Show as table" compares everyone and
sorts by any column. The pictures are read from your own prepared game; none come with this patch. If one
can't be found, the card shows the first letter of the name.

Close the game first: it writes its save when it likes, so changes are refused while it runs.

  Import from another game...   choose the BuzzPrepare folder of an older version, then the players
  Import file...                a .buzzprofiles file, or a SAVEDATA file (also a backup)
  Export selected...            players with their records and characters, as one .buzzprofiles file
  Delete selected...            removes players and their records
  Undo                          takes back the last change made in this window

Default look:

  - Click a player, then "Choose...": character and skin from the game's pictures, and the buzzer sound.
    In the game that player only has to load the profile and press "Ready!".
  - Somebody can still take another look in the game for one evening. Once the game is closed, Studio puts
    the default back: at once if Studio is open, otherwise the next time you open it. Start Studio
    before the next game in that case.
  - Two players can't have the same character or buzzer sound in one game. The window tells you if two
    defaults clash; the first one ready gets it and the game asks the other one to choose.
  - The characters of Character Roster Expansion work too. The game replaced them with other ones at every
    start before (it did not know that they were installed). While that mod is on, this patch puts a copy
    of the game's own character list archive in the mod's folder, where the game looks for it.

Most used / latest character, skin and buzzer sound:

  - Latest is the look of the player's last game.
  - The game does not keep older looks, so Studio counts them: every new game counts for the look the
    player had. Keep Studio open while you play (any window), or open it after each game. If several
    games were played without it, they all count for the latest look.
  - A player seen for the first time starts with all games on the look they have then.
  - With equal counts, the look in use now is shown.
  - Skins are numbered as in the game's list: "Aorta 3" is Aorta's third skin.
  - The counts are in game\runtime\profile-history.json. Export and import carry them along.

Good to know:

  - If a player with the same name is already there, you choose: add the records together (keeps the
    character that is there), replace, or skip. Importing the same record twice in a row does not
    count it double, but once more games were played on one side, adding it again does.
  - A player whose character is not in this game (Character Roster Expansion off) gets another one
    until it is back.
  - The game keeps totals per player, not a list of past games, and at most 32 players.
  - Backups: game\runtime\profile-backups.
